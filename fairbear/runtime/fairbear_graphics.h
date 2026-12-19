/* Fairbear graphics and sound for native programs.
 *
 * Pasted after fairbear_runtime.h only when a program draws or plays sound.
 * The drawing rules mirror fairbear/graphics.py exactly (integer math only),
 * so the interpreter and native programs produce identical pictures.
 *
 * Windows: Win32 + GDI + waveOut.  Linux: X11 (window) + ALSA loaded at run
 * time (no sound library needed to build; silent if there is no sound card).
 * The platform code is modelled on "fenster" by Serge Zaitsev (MIT licence).
 * macOS: pictures work in test (headless) mode; a real window is not done yet.
 */
#ifndef FAIRBEAR_GRAPHICS_H
#define FAIRBEAR_GRAPHICS_H

#if defined(_WIN32)
#include <mmsystem.h>
#if defined(_MSC_VER)
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "winmm.lib")
#endif
#elif defined(__APPLE__)
/* no native window yet */
#else
#include <dlfcn.h>   /* X11 and ALSA are loaded at run time: nothing extra is needed to build */
#endif

#define FB_CLAMP 100000
#define FB_MAX_SIZE 4096
#define FB_NKEYS 44
#define FB_RATE 44100
#define FB_VOICES 16

static const char *const FB_KEY_NAMES[FB_NKEYS] = {
    "a","b","c","d","e","f","g","h","i","j","k","l","m","n","o","p","q","r","s","t","u","v","w","x","y","z",
    "0","1","2","3","4","5","6","7","8","9","left","right","up","down","space","enter","escape","shift"};

static const struct { const char *name; uint32_t rgb; } FB_COLORS[] = {
    {"black", 0x000000}, {"white", 0xFFFFFF}, {"red", 0xE53935}, {"green", 0x43A047}, {"blue", 0x1E88E5},
    {"yellow", 0xFDD835}, {"orange", 0xFB8C00}, {"purple", 0x8E24AA}, {"pink", 0xF48FB1}, {"brown", 0x795548},
    {"gray", 0x9E9E9E}, {"lightgray", 0xD0D0D0}, {"darkgray", 0x505050}, {"skyblue", 0x81D4FA},
    {"darkblue", 0x0D2B6B}, {"navy", 0x0D2B6B}, {"lightblue", 0xB3E5FC}, {"darkgreen", 0x1B5E20},
    {"lightgreen", 0xA5D6A7}, {"lime", 0xC6FF00}, {"cyan", 0x00BCD4}, {"teal", 0x00897B},
    {"magenta", 0xD81B60}, {"gold", 0xFFC107}, {"silver", 0xC0C0C0}, {"beige", 0xF5E6C8},
    {"cream", 0xFFF8E1}, {"tan", 0xD2B48C}, {"darkred", 0x8B0000}, {"violet", 0xB39DDB},
    {"grey", 0x9E9E9E}, {"lightgrey", 0xD0D0D0}, {"darkgrey", 0x505050}};

static const char FB_FONT_HEX[] = "@FONT@";

static struct {
    int ready, shown, headless, ended;
    int w, h;
    uint32_t *buf;
    char title[256];
    int keys[FB_NKEYS], prev_keys[FB_NKEYS];
    int mx, my, mdown, prev_mdown;
    int64_t frame, frame_limit, last_ms;
    unsigned char font[1024];
    /* scripted input for tests */
    int nev, evpos;
    struct { int64_t frame; char what[16]; char arg[32]; int x, y; } *ev;
} fb_g;

/* ------------------------------------------------------------- helpers */
static int fb_is_headless(void) {
    const char *hl = getenv("FAIRBEAR_HEADLESS");
    return hl && !strcmp(hl, "1");
}

static void fb_normalize(const char *s, int64_t len, char *out, size_t cap) {
    size_t n = 0;
    int64_t i;
    for (i = 0; i < len && n + 1 < cap; i++) {
        char c = s[i];
        if (c == ' ' || c == '_' || c == '-' || c == '\t') continue;
        if (c >= 'A' && c <= 'Z') c = (char)(c + 32);
        out[n++] = c;
    }
    out[n] = 0;
    if (i < len) out[0] = '!';          /* far too long: never a valid name */
}

static int fb_hexval(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static uint32_t fb_color(FbValue v, int line) {
    char t[64];
    size_t i;
    FbText *s = FB_TEXT(v);
    fb_normalize(s->data, s->len, t, sizeof t);
    for (i = 0; i < sizeof FB_COLORS / sizeof FB_COLORS[0]; i++)
        if (strcmp(t, FB_COLORS[i].name) == 0) return FB_COLORS[i].rgb;
    if (strlen(t) == 7 && t[0] == '#') {
        uint32_t c = 0;
        for (i = 1; i < 7; i++) {
            int h = fb_hexval(t[i]);
            if (h < 0) break;
            c = c * 16u + (uint32_t)h;
        }
        if (i == 7) return c;
    }
    {
        char *q = fb_quoted(v);
        fb_oops(line);
        fprintf(stderr, "I don't know the color %s. Try a name like \"red\" or \"sky blue\", or rgb(255, 0, 0).\n", q);
        free(q);
        exit(1);
    }
    return 0;
}

static int fb_key(FbValue v, int line) {
    char t[64];
    int i;
    FbText *s = FB_TEXT(v);
    fb_normalize(s->data, s->len, t, sizeof t);
    if (!strcmp(t, "return")) strcpy(t, "enter");
    else if (!strcmp(t, "esc")) strcpy(t, "escape");
    else if (!strcmp(t, "spacebar")) strcpy(t, "space");
    else if (!strcmp(t, "arrowleft")) strcpy(t, "left");
    else if (!strcmp(t, "arrowright")) strcpy(t, "right");
    else if (!strcmp(t, "arrowup")) strcpy(t, "up");
    else if (!strcmp(t, "arrowdown")) strcpy(t, "down");
    for (i = 0; i < FB_NKEYS; i++) if (!strcmp(t, FB_KEY_NAMES[i])) return i;
    {
        char *q = fb_quoted(v);
        fb_oops(line);
        fprintf(stderr, "I don't know the key %s. Keys are letters, digits, \"left\", \"right\", \"up\", \"down\", \"space\", \"enter\", \"escape\" and \"shift\".\n", q);
        free(q);
        exit(1);
    }
    return 0;
}

static double fb_note(FbValue v, int line) {
    static const int steps[7] = {9, 11, 0, 2, 4, 5, 7};   /* a b c d e f g */
    char t[64];
    int step, octave = 4, i = 1, midi;
    FbText *s = FB_TEXT(v);
    fb_normalize(s->data, s->len, t, sizeof t);
    if (t[0] < 'a' || t[0] > 'g') goto bad;
    step = steps[t[0] - 'a'];
    if (t[i] == '#' || t[i] == 'b') { step += t[i] == '#' ? 1 : -1; i++; }
    if (t[i]) {
        if (t[i] < '0' || t[i] > '9' || t[i + 1]) goto bad;
        octave = t[i] - '0';
    }
    midi = (octave + 1) * 12 + step;
    return 440.0 * pow(2.0, (midi - 69) / 12.0);
bad:
    {
        char *q = fb_quoted(v);
        fb_oops(line);
        fprintf(stderr, "I don't know the note %s. Notes look like \"C4\", \"F#3\" or \"Bb5\".\n", q);
        free(q);
        exit(1);
    }
    return 0;
}

static int64_t fb_px(double d) {
    double a, fl;
    int64_t r;
    if (d != d) return 0;
    if (d > FB_CLAMP) d = FB_CLAMP;
    else if (d < -FB_CLAMP) d = -FB_CLAMP;
    a = fabs(d);
    fl = floor(a);
    r = (int64_t)fl + (a - fl >= 0.5 ? 1 : 0);
    return d < 0 ? -r : r;
}

static int64_t fb_isqrt(int64_t n) {
    int64_t s;
    if (n <= 0) return 0;
    s = (int64_t)sqrt((double)n);
    while (s * s > n) s--;
    while ((s + 1) * (s + 1) <= n) s++;
    return s;
}

static int64_t fb_ms(void) {
#ifdef _WIN32
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (int64_t)(c.QuadPart * 1000 / f.QuadPart);
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
#endif
}

static void fb_sleep_ms(int64_t ms) {
    if (ms <= 0) return;
#ifdef _WIN32
    Sleep((DWORD)ms);
#else
    {
        struct timespec ts;
        ts.tv_sec = ms / 1000;
        ts.tv_nsec = (long)(ms % 1000) * 1000000L;
        nanosleep(&ts, NULL);
    }
#endif
}

/* ---------------------------------------------------------------- sound */
static struct { double freq, phase; int64_t left, total; } fb_voice[FB_VOICES];
static int fb_audio_state = 0;     /* 0 not tried, 1 working, -1 no sound */

static float fb_mix(void) {
    float s = 0;
    int i;
    for (i = 0; i < FB_VOICES; i++) {
        if (fb_voice[i].left <= 0) continue;
        {
            int64_t done = fb_voice[i].total - fb_voice[i].left;
            double env = 1.0;
            if (done < 220) env = done / 220.0;
            if (fb_voice[i].left < 440 && fb_voice[i].left / 440.0 < env) env = fb_voice[i].left / 440.0;
            s += (float)((fb_voice[i].phase < 0.5 ? 0.12 : -0.12) * env);
            fb_voice[i].phase += fb_voice[i].freq / FB_RATE;
            if (fb_voice[i].phase >= 1.0) fb_voice[i].phase -= 1.0;
            fb_voice[i].left--;
        }
    }
    return s > 1 ? 1 : s < -1 ? -1 : s;
}

static int fb_voices_active(void) {
    int i;
    for (i = 0; i < FB_VOICES; i++) if (fb_voice[i].left > 0) return 1;
    return 0;
}

#if FB_USE_SOUND
#if defined(_WIN32)
#define FB_WBUFS 4
#define FB_WLEN 1024
static HWAVEOUT fb_wo;
static WAVEHDR fb_whdr[FB_WBUFS];
static short fb_wbuf[FB_WBUFS][FB_WLEN];
static void fb_audio_open(void) {
    WAVEFORMATEX wfx;
    int i;
    memset(&wfx, 0, sizeof wfx);
    wfx.wFormatTag = WAVE_FORMAT_PCM; wfx.nChannels = 1; wfx.nSamplesPerSec = FB_RATE;
    wfx.wBitsPerSample = 16; wfx.nBlockAlign = 2; wfx.nAvgBytesPerSec = FB_RATE * 2;
    if (waveOutOpen(&fb_wo, WAVE_MAPPER, &wfx, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR) { fb_audio_state = -1; return; }
    for (i = 0; i < FB_WBUFS; i++) {
        memset(&fb_whdr[i], 0, sizeof fb_whdr[i]);
        fb_whdr[i].lpData = (LPSTR)fb_wbuf[i];
        fb_whdr[i].dwBufferLength = FB_WLEN * 2;
        waveOutPrepareHeader(fb_wo, &fb_whdr[i], sizeof(WAVEHDR));
    }
    fb_audio_state = 1;
}
static void fb_audio_pump(void) {
    int i, j;
    if (fb_audio_state != 1) return;
    for (i = 0; i < FB_WBUFS && fb_voices_active(); i++) {
        if (fb_whdr[i].dwFlags & WHDR_INQUEUE) continue;
        for (j = 0; j < FB_WLEN; j++) fb_wbuf[i][j] = (short)(fb_mix() * 32767);
        waveOutWrite(fb_wo, &fb_whdr[i], sizeof(WAVEHDR));
    }
}
static int fb_audio_busy(void) {
    int i;
    if (fb_audio_state != 1) return 0;
    for (i = 0; i < FB_WBUFS; i++) if (fb_whdr[i].dwFlags & WHDR_INQUEUE) return 1;
    return 0;
}
#elif defined(__APPLE__)
static void fb_audio_open(void) { fb_audio_state = -1; }
static void fb_audio_pump(void) {}
static int fb_audio_busy(void) { return 0; }
#else
static void *fb_pcm;
static int (*fb_snd_open)(void **, const char *, int, int);
static int (*fb_snd_params)(void *, int, int, unsigned, unsigned, int, unsigned);
static long (*fb_snd_avail)(void *);
static long (*fb_snd_write)(void *, const void *, unsigned long);
static int (*fb_snd_recover)(void *, int, int);
static void fb_snd_quiet(const char *file, int line, const char *fn, int err, const char *fmt, ...) {
    (void)file; (void)line; (void)fn; (void)err; (void)fmt;
}
static void fb_audio_open(void) {
    void *lib = dlopen("libasound.so.2", RTLD_NOW);
    int (*set_handler)(void (*)(const char *, int, const char *, int, const char *, ...));
    fb_audio_state = -1;
    if (!lib) return;
    *(void **)&set_handler = dlsym(lib, "snd_lib_error_set_handler");
    if (set_handler) set_handler(fb_snd_quiet);
    *(void **)&fb_snd_open = dlsym(lib, "snd_pcm_open");
    *(void **)&fb_snd_params = dlsym(lib, "snd_pcm_set_params");
    *(void **)&fb_snd_avail = dlsym(lib, "snd_pcm_avail");
    *(void **)&fb_snd_write = dlsym(lib, "snd_pcm_writei");
    *(void **)&fb_snd_recover = dlsym(lib, "snd_pcm_recover");
    if (!fb_snd_open || !fb_snd_params || !fb_snd_avail || !fb_snd_write || !fb_snd_recover) return;
    /* playback, non-blocking; float little-endian, interleaved, mono, 44.1 kHz, 60 ms */
    if (fb_snd_open(&fb_pcm, "default", 0, 1) != 0) return;
    if (fb_snd_params(fb_pcm, 14, 3, 1, FB_RATE, 1, 60000) != 0) return;
    fb_audio_state = 1;
}
static void fb_audio_pump(void) {
    float tmp[1024];
    if (fb_audio_state != 1) return;
    while (fb_voices_active()) {
        long n = fb_snd_avail(fb_pcm), i, w;
        if (n < 0) { fb_snd_recover(fb_pcm, (int)n, 1); n = fb_snd_avail(fb_pcm); if (n < 0) return; }
        if (n == 0) return;
        if (n > 1024) n = 1024;
        for (i = 0; i < n; i++) tmp[i] = fb_mix();
        w = fb_snd_write(fb_pcm, tmp, (unsigned long)n);
        if (w < 0) fb_snd_recover(fb_pcm, (int)w, 1);
    }
}
static int fb_audio_busy(void) { return 0; }
#endif

static void fb_play(double freq, double seconds) {
    int i;
    if (fb_is_headless()) return;
    if (fb_audio_state == 0) fb_audio_open();
    if (fb_audio_state != 1) return;
    if (!(freq == freq) || !(seconds == seconds)) return;
    if (freq < 20) freq = 20;
    if (freq > 20000) freq = 20000;
    if (seconds <= 0) return;
    if (seconds > 10) seconds = 10;
    for (i = 0; i < FB_VOICES; i++) {
        if (fb_voice[i].left <= 0) {
            fb_voice[i].freq = freq;
            fb_voice[i].phase = 0;
            fb_voice[i].total = fb_voice[i].left = (int64_t)(seconds * FB_RATE);
            break;
        }
    }
    fb_audio_pump();
}
#else
static void fb_audio_pump(void) {}
static int fb_audio_busy(void) { return 0; }
#endif

static void fb_beep(double freq, double seconds, int line) {
    (void)line;
#if FB_USE_SOUND
    fb_play(freq, seconds);
#else
    (void)freq; (void)seconds;
#endif
}

static void fb_play_note(FbValue note, double seconds, int line) {
    double f = fb_note(note, line);
#if FB_USE_SOUND
    fb_play(f, seconds);
#else
    (void)f; (void)seconds;
#endif
}

/* -------------------------------------------------------------- window */
static void fb_present(void);
static void fb_poll(void);
static void fb_open_window(int line);

static void fb_script_load(void) {
    const char *path = getenv("FAIRBEAR_INPUT");
    FILE *f;
    char line[256];
    if (!path || !*path || !(f = fopen(path, "r"))) return;
    while (fgets(line, sizeof line, f)) {
        long long fr;
        char what[16] = "", arg[32] = "";
        int x = 0, y = 0;
        int n = sscanf(line, "%lld %15s %31s %d", &fr, what, arg, &y);
        if (n < 2) continue;
        if (!strcmp(what, "mouse")) { x = atoi(arg); }
        fb_g.ev = realloc(fb_g.ev, sizeof(*fb_g.ev) * (size_t)(fb_g.nev + 1));
        if (!fb_g.ev) fb_out_of_memory();
        fb_g.ev[fb_g.nev].frame = fr;
        strcpy(fb_g.ev[fb_g.nev].what, what);
        strcpy(fb_g.ev[fb_g.nev].arg, arg);
        fb_g.ev[fb_g.nev].x = x;
        fb_g.ev[fb_g.nev].y = y;
        fb_g.nev++;
    }
    fclose(f);
}

static void fb_script_apply(void) {
    while (fb_g.evpos < fb_g.nev && fb_g.ev[fb_g.evpos].frame <= fb_g.frame) {
        const char *w = fb_g.ev[fb_g.evpos].what;
        if (fb_g.ev[fb_g.evpos].frame == fb_g.frame) {
            if (!strcmp(w, "press") || !strcmp(w, "release")) {
                int i;
                for (i = 0; i < FB_NKEYS; i++)
                    if (!strcmp(fb_g.ev[fb_g.evpos].arg, FB_KEY_NAMES[i])) fb_g.keys[i] = w[0] == 'p';
            } else if (!strcmp(w, "mouse")) {
                fb_g.mx = fb_g.ev[fb_g.evpos].x;
                fb_g.my = fb_g.ev[fb_g.evpos].y;
            } else if (!strcmp(w, "down")) fb_g.mdown = 1;
            else if (!strcmp(w, "up")) fb_g.mdown = 0;
        }
        fb_g.evpos++;
    }
}

static void fb_gfx_init(int w, int h, const char *title, int line) {
    const char *lim = getenv("FAIRBEAR_FRAMES");
    const char *hl = getenv("FAIRBEAR_HEADLESS");
    int i;
    fb_g.ready = 1;
    fb_g.w = w;
    fb_g.h = h;
    snprintf(fb_g.title, sizeof fb_g.title, "%s", title);
    fb_g.buf = (uint32_t *)calloc((size_t)w * (size_t)h, sizeof(uint32_t));
    if (!fb_g.buf) fb_out_of_memory();
    for (i = 0; i < 1024; i++) fb_g.font[i] = (unsigned char)(fb_hexval(FB_FONT_HEX[2 * i]) * 16 + fb_hexval(FB_FONT_HEX[2 * i + 1]));
    fb_g.headless = hl && !strcmp(hl, "1");
    fb_g.frame_limit = lim && *lim ? strtoll(lim, NULL, 10) : -1;
    fb_script_load();
    fb_script_apply();
#if FB_USE_WINDOW
    if (!fb_g.headless) fb_open_window(line);
#else
    (void)line;
#endif
    fb_g.last_ms = fb_ms();
}

static void fb_ensure(int line) {
    if (!fb_g.ready) fb_gfx_init(800, 600, "Fairbear", line);
}

static void fb_window(double w, double h, FbValue title, int line) {
    int64_t W = fb_px(w), H = fb_px(h);
    if (fb_g.ready) fb_fail(line, "The window is already open. Call window(...) before drawing anything.");
    if (W < 1 || H < 1 || W > FB_MAX_SIZE || H > FB_MAX_SIZE)
        fb_fail(line, "A window must be between 1 and %d pixels wide and tall, not %lld by %lld.", FB_MAX_SIZE, (long long)W, (long long)H);
    fb_gfx_init((int)W, (int)H, FB_TEXT(title)->data, line);
}

static void fb_save_screenshot(void) {
    const char *path = getenv("FAIRBEAR_SCREENSHOT");
    FILE *f;
    int64_t i, n;
    if (!fb_g.ready || !path || !*path || !(f = fopen(path, "wb"))) return;
    fprintf(f, "P6\n%d %d\n255\n", fb_g.w, fb_g.h);
    n = (int64_t)fb_g.w * fb_g.h;
    for (i = 0; i < n; i++) {
        unsigned char px[3];
        px[0] = (unsigned char)(fb_g.buf[i] >> 16);
        px[1] = (unsigned char)(fb_g.buf[i] >> 8);
        px[2] = (unsigned char)fb_g.buf[i];
        fwrite(px, 1, 3, f);
    }
    fclose(f);
}

static void fb_close_window(void);

/* the window was closed or the test frame limit was reached */
static void fb_end_program(void) {
    fb_save_screenshot();
    fb_close_window();
    fflush(stdout);
    exit(0);
}

/* normal end of the program: keep a shown picture on screen until closed */
static void fb_gfx_finish(void) {
    int64_t start = fb_ms();
    while ((fb_voices_active() || fb_audio_busy()) && fb_ms() - start < 15000) {
        fb_audio_pump();
        fb_sleep_ms(5);
    }
    if (fb_g.ready) {
        fb_save_screenshot();
#if FB_USE_WINDOW
        if (!fb_g.headless) {
            for (;;) {               /* keep the picture up until the window is closed */
                fb_present();
                fb_poll();
                fb_sleep_ms(16);
            }
        }
#endif
    }
    free(fb_g.buf);
    free(fb_g.ev);
    fb_g.buf = NULL;
    fb_g.ev = NULL;
}

/* --------------------------------------------------------------- drawing */
static void fb_span(int64_t y, int64_t x0, int64_t x1, uint32_t c) {
    uint32_t *row;
    int64_t x;
    if (y < 0 || y >= fb_g.h) return;
    if (x0 < 0) x0 = 0;
    if (x1 >= fb_g.w) x1 = fb_g.w - 1;
    if (x0 > x1) return;
    row = fb_g.buf + y * fb_g.w;
    for (x = x0; x <= x1; x++) row[x] = c;
}

static void fb_rect_px(int64_t x, int64_t y, int64_t w, int64_t h, uint32_t c) {
    int64_t yy, top, bottom;
    if (w <= 0 || h <= 0) return;
    top = y > 0 ? y : 0;
    bottom = y + h < fb_g.h ? y + h : fb_g.h;
    for (yy = top; yy < bottom; yy++) fb_span(yy, x, x + w - 1, c);
}

static void fb_plot(int64_t x, int64_t y, uint32_t c) {
    if (x >= 0 && x < fb_g.w && y >= 0 && y < fb_g.h) fb_g.buf[y * fb_g.w + x] = c;
}

static void fb_line_px(int64_t x0, int64_t y0, int64_t x1, int64_t y1, uint32_t c) {
    int64_t dx = x1 > x0 ? x1 - x0 : x0 - x1, dy = -(y1 > y0 ? y1 - y0 : y0 - y1);
    int64_t sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1, err = dx + dy, e2;
    for (;;) {
        fb_plot(x0, y0, c);
        if (x0 == x1 && y0 == y1) return;
        e2 = 2 * err;
        if (e2 >= dy) { err += dy; x0 += sx; }
        if (e2 <= dx) { err += dx; y0 += sy; }
    }
}

static void fb_background(FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    int64_t i, n;
    fb_ensure(line);
    n = (int64_t)fb_g.w * fb_g.h;
    for (i = 0; i < n; i++) fb_g.buf[i] = c;
}

static void fb_rectangle(double x, double y, double w, double h, FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    fb_ensure(line);
    fb_rect_px(fb_px(x), fb_px(y), fb_px(w), fb_px(h), c);
}

static void fb_circle(double x, double y, double r, FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    int64_t cx = fb_px(x), cy = fb_px(y), R = fb_px(r), dy, lo, hi;
    fb_ensure(line);
    if (R < 0) return;
    lo = -R > -cy ? -R : -cy;
    hi = R < fb_g.h - 1 - cy ? R : fb_g.h - 1 - cy;
    for (dy = lo; dy <= hi; dy++) {
        int64_t dx = fb_isqrt(R * R - dy * dy);
        fb_span(cy + dy, cx - dx, cx + dx, c);
    }
}

static void fb_line(double x0, double y0, double x1, double y1, FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    fb_ensure(line);
    fb_line_px(fb_px(x0), fb_px(y0), fb_px(x1), fb_px(y1), c);
}

static void fb_triangle(double ax, double ay, double bx, double by, double qx, double qy, FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    int64_t x0 = fb_px(ax), y0 = fb_px(ay), x1 = fb_px(bx), y1 = fb_px(by), x2 = fb_px(qx), y2 = fb_px(qy);
    int64_t area, top, bottom, left, right, x, y, t;
    fb_ensure(line);
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0);
    if (area == 0) {
        fb_line_px(x0, y0, x1, y1, c);
        fb_line_px(x1, y1, x2, y2, c);
        return;
    }
    if (area < 0) { t = x1; x1 = x2; x2 = t; t = y1; y1 = y2; y2 = t; }
    top = y0 < y1 ? (y0 < y2 ? y0 : y2) : (y1 < y2 ? y1 : y2);
    bottom = y0 > y1 ? (y0 > y2 ? y0 : y2) : (y1 > y2 ? y1 : y2);
    left = x0 < x1 ? (x0 < x2 ? x0 : x2) : (x1 < x2 ? x1 : x2);
    right = x0 > x1 ? (x0 > x2 ? x0 : x2) : (x1 > x2 ? x1 : x2);
    if (top < 0) top = 0;
    if (bottom > fb_g.h - 1) bottom = fb_g.h - 1;
    if (left < 0) left = 0;
    if (right > fb_g.w - 1) right = fb_g.w - 1;
    for (y = top; y <= bottom; y++) {
        int64_t first = -1, last = -1;
        for (x = left; x <= right; x++) {
            if ((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0) >= 0 &&
                (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) >= 0 &&
                (x0 - x2) * (y - y2) - (y0 - y2) * (x - x2) >= 0) {
                if (first < 0) first = x;
                last = x;
            } else if (first >= 0) {
                break;
            }
        }
        if (first >= 0) fb_span(y, first, last, c);
    }
}

static void fb_write(FbValue text, double x, double y, double size, FbValue color, int line) {
    uint32_t c = fb_color(color, line);
    FbText *t = FB_TEXT(text);
    int64_t X = fb_px(x), Y = fb_px(y), S = fb_px(size), scale, cx, i = 0;
    fb_ensure(line);
    scale = (S + 4) / 8;
    if (scale < 1) scale = 1;
    cx = X;
    while (i < t->len) {
        unsigned char ch = (unsigned char)t->data[i];
        int64_t n = fb_utf8_len(ch), row, col;
        int code = ch;
        if (i + n > t->len) n = t->len - i;
        i += n;
        if (code == '\n') { cx = X; Y += 10 * scale; continue; }
        if (n > 1 || code >= 128 || code < 32) code = '?';
        for (row = 0; row < 8; row++) {
            unsigned char bits = fb_g.font[code * 8 + row];
            for (col = 0; col < 8; col++)
                if (bits >> col & 1) fb_rect_px(cx + col * scale, Y + row * scale, scale, scale, c);
        }
        cx += 8 * scale;
    }
}

/* ----------------------------------------------------------- frames + input */
static void fb_next_frame(int line) {
    int i;
    fb_ensure(line);
#if FB_USE_WINDOW
    if (!fb_g.headless) fb_present();
#endif
    fb_g.frame++;
    if (fb_g.frame_limit >= 0 && fb_g.frame >= fb_g.frame_limit) fb_end_program();
    for (i = 0; i < FB_NKEYS; i++) fb_g.prev_keys[i] = fb_g.keys[i];
    fb_g.prev_mdown = fb_g.mdown;
    fb_script_apply();
#if FB_USE_WINDOW
    if (!fb_g.headless) {
        int64_t now;
        fb_poll();
        fb_audio_pump();
        now = fb_ms();
        if (now - fb_g.last_ms < 16) fb_sleep_ms(16 - (now - fb_g.last_ms));
        fb_g.last_ms = fb_ms();
        fb_audio_pump();
    }
#endif
}

static void fb_wait(double seconds, int line) {
    int64_t end;
    (void)line;
    if (!(seconds == seconds) || seconds <= 0) return;
    if (seconds > 3600) seconds = 3600;
    fflush(stdout);
    if (fb_is_headless()) return;
    end = fb_ms() + (int64_t)(seconds * 1000);
    while (fb_ms() < end) {
        fb_audio_pump();
#if FB_USE_WINDOW
        if (fb_g.ready) fb_poll();
#endif
        fb_sleep_ms(end - fb_ms() < 5 ? end - fb_ms() : 5);
    }
}

static int fb_key_down(FbValue k, int line) { int i = fb_key(k, line); fb_ensure(line); return fb_g.keys[i]; }
static int fb_key_pressed(FbValue k, int line) { int i = fb_key(k, line); fb_ensure(line); return fb_g.keys[i] && !fb_g.prev_keys[i]; }
static int64_t fb_mouse_x(int line) { fb_ensure(line); return fb_g.mx; }
static int64_t fb_mouse_y(int line) { fb_ensure(line); return fb_g.my; }
static int fb_mouse_down(int line) { fb_ensure(line); return fb_g.mdown; }
static int fb_mouse_clicked(int line) { fb_ensure(line); return fb_g.mdown && !fb_g.prev_mdown; }

static FbValue fb_rgb(int64_t r, int64_t g, int64_t b) {
    char s[8];
    r = r < 0 ? 0 : r > 255 ? 255 : r;
    g = g < 0 ? 0 : g > 255 ? 255 : g;
    b = b < 0 ? 0 : b > 255 ? 255 : b;
    snprintf(s, sizeof s, "#%02x%02x%02x", (int)r, (int)g, (int)b);
    return fb_text_n(s, 7);
}

static double fb_distance(double x0, double y0, double x1, double y1) {
    return sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0));
}

/* ------------------------------------------------------- platform windows */
#if FB_USE_WINDOW && defined(_WIN32)
static HWND fb_hwnd;
static int fb_vk_to_key(WPARAM vk) {
    if (vk >= 'A' && vk <= 'Z') return (int)(vk - 'A');
    if (vk >= '0' && vk <= '9') return 26 + (int)(vk - '0');
    switch (vk) {
    case VK_LEFT: return 36; case VK_RIGHT: return 37; case VK_UP: return 38; case VK_DOWN: return 39;
    case VK_SPACE: return 40; case VK_RETURN: return 41; case VK_ESCAPE: return 42; case VK_SHIFT: return 43;
    }
    return -1;
}
static LRESULT CALLBACK fb_wndproc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_PAINT: {
        PAINTSTRUCT ps;
        BITMAPINFO bi;
        HDC hdc = BeginPaint(hwnd, &ps);
        memset(&bi, 0, sizeof bi);
        bi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bi.bmiHeader.biWidth = fb_g.w;
        bi.bmiHeader.biHeight = -fb_g.h;
        bi.bmiHeader.biPlanes = 1;
        bi.bmiHeader.biBitCount = 32;
        bi.bmiHeader.biCompression = BI_RGB;
        SetDIBitsToDevice(hdc, 0, 0, fb_g.w, fb_g.h, 0, 0, 0, fb_g.h, fb_g.buf, &bi, DIB_RGB_COLORS);
        EndPaint(hwnd, &ps);
        return 0;
    }
    case WM_ERASEBKGND: return 1;
    case WM_CLOSE: fb_g.ended = 1; return 0;
    case WM_LBUTTONDOWN: fb_g.mdown = 1; SetCapture(hwnd); return 0;
    case WM_LBUTTONUP: fb_g.mdown = 0; ReleaseCapture(); return 0;
    case WM_MOUSEMOVE: fb_g.mx = (short)LOWORD(lp); fb_g.my = (short)HIWORD(lp); return 0;
    case WM_KEYDOWN: case WM_KEYUP: case WM_SYSKEYDOWN: case WM_SYSKEYUP: {
        int k = fb_vk_to_key(wp);
        if (k >= 0) fb_g.keys[k] = (msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN);
        if (msg == WM_SYSKEYDOWN || msg == WM_SYSKEYUP) break;
        return 0;
    }
    case WM_KILLFOCUS: memset(fb_g.keys, 0, sizeof fb_g.keys); fb_g.mdown = 0; return 0;
    }
    return DefWindowProcA(hwnd, msg, wp, lp);
}
static void fb_open_window(int line) {
    WNDCLASSA wc;
    RECT r;
    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    memset(&wc, 0, sizeof wc);
    wc.lpfnWndProc = fb_wndproc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.lpszClassName = "FairbearWindow";
    RegisterClassA(&wc);
    r.left = 0; r.top = 0; r.right = fb_g.w; r.bottom = fb_g.h;
    AdjustWindowRect(&r, style, FALSE);
    timeBeginPeriod(1);
    {
        /* titles are UTF-8; Windows wants UTF-16 */
        wchar_t wt[256];
        MultiByteToWideChar(CP_UTF8, 0, fb_g.title, -1, wt, 256);
        fb_hwnd = CreateWindowExA(0, "FairbearWindow", "", style, CW_USEDEFAULT, CW_USEDEFAULT,
                                  r.right - r.left, r.bottom - r.top, NULL, NULL, wc.hInstance, NULL);
        if (!fb_hwnd) fb_fail(line, "Fairbear couldn't open a window on this computer.");
        SetWindowTextW(fb_hwnd, wt);
    }
    ShowWindow(fb_hwnd, SW_SHOWNORMAL);
    SetForegroundWindow(fb_hwnd);
    fb_g.shown = 1;
}
static void fb_poll(void) {
    MSG msg;
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    if (fb_g.ended) fb_end_program();
}
static void fb_present(void) {
    InvalidateRect(fb_hwnd, NULL, FALSE);
    UpdateWindow(fb_hwnd);
}
static void fb_close_window(void) {
    if (fb_hwnd) DestroyWindow(fb_hwnd);
    fb_hwnd = NULL;
}
#elif FB_USE_WINDOW && defined(__APPLE__)
static void fb_open_window(int line) {
    fb_fail(line, "Graphics windows don't work on macOS yet, sorry! (They work on Windows and Linux.)");
}
static void fb_poll(void) {}
static void fb_present(void) {}
static void fb_close_window(void) {}
#elif FB_USE_WINDOW
/* X11, loaded with dlopen. The few types and constants used are declared
 * here (they are part of the stable X11 ABI), so no X11 headers are needed. */
typedef unsigned long FbXID;
typedef struct { int type; unsigned long serial; int send_event; void *display; FbXID window, root, subwindow;
                 unsigned long time; int x, y, x_root, y_root; unsigned int state, keycode; int same_screen; } FbXKeyEvent;
typedef struct { int type; unsigned long serial; int send_event; void *display; FbXID window, root, subwindow;
                 unsigned long time; int x, y, x_root, y_root; unsigned int state, button; int same_screen; } FbXButtonEvent;
typedef struct { int type; unsigned long serial; int send_event; void *display; FbXID window, root, subwindow;
                 unsigned long time; int x, y, x_root, y_root; unsigned int state; char is_hint; int same_screen; } FbXMotionEvent;
typedef struct { int type; unsigned long serial; int send_event; void *display; FbXID window;
                 FbXID message_type; int format; union { char b[20]; short s[10]; long l[5]; } data; } FbXClientEvent;
typedef union { int type; FbXKeyEvent xkey; FbXButtonEvent xbutton; FbXMotionEvent xmotion;
                FbXClientEvent xclient; long pad[24]; } FbXEvent;
typedef struct { long flags; int x, y, width, height, min_width, min_height, max_width, max_height;
                 int width_inc, height_inc; struct { int x, y; } min_aspect, max_aspect;
                 int base_width, base_height, win_gravity; } FbXSizeHints;
enum { FBX_KeyPress = 2, FBX_KeyRelease = 3, FBX_ButtonPress = 4, FBX_ButtonRelease = 5, FBX_MotionNotify = 6,
       FBX_FocusOut = 10, FBX_ClientMessage = 33 };
#define FBX_EVENT_MASK ((1L << 0) | (1L << 1) | (1L << 2) | (1L << 3) | (1L << 6) | (1L << 15) | (1L << 21))

static struct {
    void *(*OpenDisplay)(const char *);
    int (*DefaultScreen)(void *);
    FbXID (*RootWindow)(void *, int);
    unsigned long (*BlackPixel)(void *, int);
    void *(*DefaultVisual)(void *, int);
    int (*DefaultDepth)(void *, int);
    FbXID (*CreateSimpleWindow)(void *, FbXID, int, int, unsigned, unsigned, unsigned, unsigned long, unsigned long);
    int (*SelectInput)(void *, FbXID, long);
    FbXSizeHints *(*AllocSizeHints)(void);
    void (*SetWMNormalHints)(void *, FbXID, FbXSizeHints *);
    int (*Free)(void *);
    int (*StoreName)(void *, FbXID, const char *);
    int (*ChangeProperty)(void *, FbXID, FbXID, FbXID, int, int, const unsigned char *, int);
    FbXID (*InternAtom)(void *, const char *, int);
    int (*SetWMProtocols)(void *, FbXID, FbXID *, int);
    void *(*CreateGC)(void *, FbXID, unsigned long, void *);
    int (*MapWindow)(void *, FbXID);
    void *(*CreateImage)(void *, void *, unsigned, int, int, char *, unsigned, unsigned, int, int);
    int (*Sync)(void *, int);
    int (*Pending)(void *);
    int (*NextEvent)(void *, FbXEvent *);
    int (*EventsQueued)(void *, int);
    int (*PeekEvent)(void *, FbXEvent *);
    unsigned long (*LookupKeysym)(FbXKeyEvent *, int);
    int (*PutImage)(void *, FbXID, void *, void *, int, int, int, int, unsigned, unsigned);
    int (*Flush)(void *);
    int (*FreeGC)(void *, void *);
    int (*DestroyWindow)(void *, FbXID);
    int (*CloseDisplay)(void *);
} fbx;

static void *fb_dpy;
static FbXID fb_win;
static void *fb_gc;
static void *fb_img;
static FbXID fb_wm_delete;

static int fb_x11_load(void) {
    void *lib = dlopen("libX11.so.6", RTLD_NOW);
    if (!lib) lib = dlopen("libX11.so", RTLD_NOW);
    if (!lib) return 0;
#define FBX_SYM(field, name) if (!(*(void **)&fbx.field = dlsym(lib, name))) return 0
    FBX_SYM(OpenDisplay, "XOpenDisplay"); FBX_SYM(DefaultScreen, "XDefaultScreen");
    FBX_SYM(RootWindow, "XRootWindow"); FBX_SYM(BlackPixel, "XBlackPixel");
    FBX_SYM(DefaultVisual, "XDefaultVisual"); FBX_SYM(DefaultDepth, "XDefaultDepth");
    FBX_SYM(CreateSimpleWindow, "XCreateSimpleWindow"); FBX_SYM(SelectInput, "XSelectInput");
    FBX_SYM(AllocSizeHints, "XAllocSizeHints"); FBX_SYM(SetWMNormalHints, "XSetWMNormalHints");
    FBX_SYM(Free, "XFree"); FBX_SYM(StoreName, "XStoreName"); FBX_SYM(ChangeProperty, "XChangeProperty");
    FBX_SYM(InternAtom, "XInternAtom"); FBX_SYM(SetWMProtocols, "XSetWMProtocols"); FBX_SYM(CreateGC, "XCreateGC");
    FBX_SYM(MapWindow, "XMapWindow"); FBX_SYM(CreateImage, "XCreateImage"); FBX_SYM(Sync, "XSync");
    FBX_SYM(Pending, "XPending"); FBX_SYM(NextEvent, "XNextEvent"); FBX_SYM(EventsQueued, "XEventsQueued");
    FBX_SYM(PeekEvent, "XPeekEvent"); FBX_SYM(LookupKeysym, "XLookupKeysym"); FBX_SYM(PutImage, "XPutImage");
    FBX_SYM(Flush, "XFlush"); FBX_SYM(FreeGC, "XFreeGC"); FBX_SYM(DestroyWindow, "XDestroyWindow");
    FBX_SYM(CloseDisplay, "XCloseDisplay");
#undef FBX_SYM
    return 1;
}

static int fb_keysym_to_key(unsigned long k) {
    if (k >= 0x61 && k <= 0x7a) return (int)(k - 0x61);          /* a-z */
    if (k >= 0x41 && k <= 0x5a) return (int)(k - 0x41);          /* A-Z */
    if (k >= 0x30 && k <= 0x39) return 26 + (int)(k - 0x30);     /* 0-9 */
    switch (k) {
    case 0xff51: return 36; case 0xff53: return 37; case 0xff52: return 38; case 0xff54: return 39;
    case 0x20: return 40; case 0xff0d: case 0xff8d: return 41; case 0xff1b: return 42;
    case 0xffe1: case 0xffe2: return 43;
    }
    return -1;
}

static void fb_open_window(int line) {
    int screen;
    FbXSizeHints *hints;
    if (!fb_x11_load())
        fb_fail(line, "Fairbear couldn't open a window: the X11 library (libX11) isn't installed on this computer.");
    fb_dpy = fbx.OpenDisplay(NULL);
    if (!fb_dpy) fb_fail(line, "Fairbear couldn't open a window: no screen was found (is this a desktop session?).");
    screen = fbx.DefaultScreen(fb_dpy);
    fb_win = fbx.CreateSimpleWindow(fb_dpy, fbx.RootWindow(fb_dpy, screen), 0, 0, (unsigned)fb_g.w, (unsigned)fb_g.h,
                                    0, fbx.BlackPixel(fb_dpy, screen), fbx.BlackPixel(fb_dpy, screen));
    fbx.SelectInput(fb_dpy, fb_win, FBX_EVENT_MASK);
    hints = fbx.AllocSizeHints();
    if (hints) {
        hints->flags = (1L << 4) | (1L << 5);                    /* PMinSize | PMaxSize: fixed size */
        hints->min_width = hints->max_width = fb_g.w;
        hints->min_height = hints->max_height = fb_g.h;
        fbx.SetWMNormalHints(fb_dpy, fb_win, hints);
        fbx.Free(hints);
    }
    fbx.StoreName(fb_dpy, fb_win, fb_g.title);
    fbx.ChangeProperty(fb_dpy, fb_win, fbx.InternAtom(fb_dpy, "_NET_WM_NAME", 0), fbx.InternAtom(fb_dpy, "UTF8_STRING", 0),
                       8, 0, (const unsigned char *)fb_g.title, (int)strlen(fb_g.title));
    fb_wm_delete = fbx.InternAtom(fb_dpy, "WM_DELETE_WINDOW", 0);
    fbx.SetWMProtocols(fb_dpy, fb_win, &fb_wm_delete, 1);
    fb_gc = fbx.CreateGC(fb_dpy, fb_win, 0, NULL);
    fbx.MapWindow(fb_dpy, fb_win);
    fb_img = fbx.CreateImage(fb_dpy, fbx.DefaultVisual(fb_dpy, screen), (unsigned)fbx.DefaultDepth(fb_dpy, screen),
                             2 /* ZPixmap */, 0, (char *)fb_g.buf, (unsigned)fb_g.w, (unsigned)fb_g.h, 32, 0);
    if (!fb_img) fb_fail(line, "Fairbear couldn't open a window on this screen.");
    fbx.Sync(fb_dpy, 0);
    fb_g.shown = 1;
}

static void fb_poll(void) {
    while (fbx.Pending(fb_dpy)) {
        FbXEvent ev;
        fbx.NextEvent(fb_dpy, &ev);
        switch (ev.type) {
        case FBX_ClientMessage:
            if ((FbXID)ev.xclient.data.l[0] == fb_wm_delete) fb_end_program();
            break;
        case FBX_KeyPress:
        case FBX_KeyRelease: {
            int k;
            if (ev.type == FBX_KeyRelease && fbx.EventsQueued(fb_dpy, 1 /* QueuedAfterReading */)) {
                FbXEvent nx;
                fbx.PeekEvent(fb_dpy, &nx);
                if (nx.type == FBX_KeyPress && nx.xkey.time == ev.xkey.time && nx.xkey.keycode == ev.xkey.keycode) {
                    fbx.NextEvent(fb_dpy, &nx);      /* key auto-repeat: the key never went up */
                    break;
                }
            }
            k = fb_keysym_to_key(fbx.LookupKeysym(&ev.xkey, 0));
            if (k >= 0) fb_g.keys[k] = ev.type == FBX_KeyPress;
            break;
        }
        case FBX_ButtonPress:
        case FBX_ButtonRelease:
            if (ev.xbutton.button == 1) fb_g.mdown = ev.type == FBX_ButtonPress;
            fb_g.mx = ev.xbutton.x;
            fb_g.my = ev.xbutton.y;
            break;
        case FBX_MotionNotify:
            fb_g.mx = ev.xmotion.x;
            fb_g.my = ev.xmotion.y;
            break;
        case FBX_FocusOut:
            memset(fb_g.keys, 0, sizeof fb_g.keys);
            fb_g.mdown = 0;
            break;
        }
    }
}

static void fb_present(void) {
    fbx.PutImage(fb_dpy, fb_win, fb_gc, fb_img, 0, 0, 0, 0, (unsigned)fb_g.w, (unsigned)fb_g.h);
    fbx.Flush(fb_dpy);
}

static void fb_close_window(void) {
    if (!fb_dpy) return;
    /* the image's pixels belong to fb_g.buf, so the image itself is left for the exit */
    fbx.FreeGC(fb_dpy, fb_gc);
    fbx.DestroyWindow(fb_dpy, fb_win);
    fbx.CloseDisplay(fb_dpy);
    fb_dpy = NULL;
}
#else
static void fb_open_window(int line) { (void)line; }
static void fb_poll(void) {}
static void fb_present(void) {}
static void fb_close_window(void) {}
#endif

#endif /* FAIRBEAR_GRAPHICS_H */
