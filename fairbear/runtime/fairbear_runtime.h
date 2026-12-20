/* Fairbear runtime: memory-safe values for programs compiled to C.
 *
 * Every Fairbear value is an FbValue. Numbers, decimals and booleans live
 * inline; text, lists, structures and enum values are heap objects with a
 * reference count. Fairbear has value semantics (assigning a list makes an
 * independent copy, as far as the program can tell), implemented with
 * copy-on-write: a shared object is copied the moment someone changes it.
 * Because a value can never contain a reference to itself, reference
 * counting frees everything - no garbage collector, no leaks, no dangling
 * pointers. Every list/text access is bounds-checked and whole-number math
 * is overflow-checked, so a mistake becomes a friendly message, never a
 * crash or silent corruption.
 *
 * This file is pasted at the top of every generated program, so the output
 * .c file is completely standalone. Works with gcc, clang, MSVC and tcc.
 */
#ifndef FAIRBEAR_RUNTIME_H
#define FAIRBEAR_RUNTIME_H

#if defined(_MSC_VER)
#define _CRT_SECURE_NO_WARNINGS 1
#endif
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#if !defined(_WIN32) && !defined(_DEFAULT_SOURCE)
#define _DEFAULT_SOURCE 1
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <math.h>
#include <time.h>
#include <setjmp.h>
/* MinGW's setjmp records the frame for a Windows SEH unwind, and GCC 15 at -O2 can make
 * that unwind loop forever. Fairbear cleans up its own work (the root stack), so a plain
 * jump is all `try` needs: passing NULL turns the SEH unwind off. */
#if defined(__MINGW32__) && defined(_WIN64)
#define FB_SETJMP(b) _setjmp((b), NULL)
#else
#define FB_SETJMP(b) setjmp(b)
#endif
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <process.h>
#define fb_getpid() ((int64_t)_getpid())
#else
#include <unistd.h>
#include <pthread.h>
#define fb_getpid() ((int64_t)getpid())
#endif

#define FB_MAX_DEPTH 10000

typedef enum { FB_K_NOTHING = 0, FB_K_NUM, FB_K_DEC, FB_K_BOOL, FB_K_OBJ } FbKind;
typedef enum { FB_O_TEXT = 1, FB_O_LIST, FB_O_RECORD, FB_O_VARIANT, FB_O_DICT, FB_O_NUMBERS } FbObjKind;

typedef struct FbObj { int64_t rc; int kind; } FbObj;   /* rc < 0: immortal literal */
typedef struct FbValue { int k; union { int64_t n; double d; int b; FbObj *o; } u; } FbValue;

typedef struct FbType {
    const char *name;
    int is_enum;
    int count;                    /* fields (structure) or variants (enum) */
    const char *const *names;
    const int *arity;             /* enum only: values carried by each variant */
} FbType;

typedef struct FbText { FbObj h; int64_t len, chars, cap; char data[1]; } FbText;
typedef struct FbList { FbObj h; int64_t len, cap; FbValue *items; } FbList;
typedef struct FbRecord { FbObj h; const FbType *type; int tag; int64_t n; FbValue f[1]; } FbRecord;
/* dictionary: entries in the order they were added, plus a hash index of entry positions
 * (open addressing; slot holds position + 1, 0 = empty). Keys are Text or whole Numbers. */
typedef struct FbDict { FbObj h; int64_t len, cap, icap; FbValue *keys, *vals; int64_t *index; } FbDict;

#define FB_N(v) ((v).u.n)
#define FB_D(v) ((v).u.d)
#define FB_B(v) ((v).u.b)
#define FB_TEXT(v) ((FbText *)(v).u.o)
#define FB_LIST(v) ((FbList *)(v).u.o)
#define FB_REC(v) ((FbRecord *)(v).u.o)
#define FB_DICT(v) ((FbDict *)(v).u.o)

static int64_t fb_live_objects = 0;
static const char *const *fb_file_names = NULL;   /* set by the program: file number -> name */
static int fb_file_count = 0;
static int fb_depth = 0;
static uint64_t fb_rng_state = 0;

/* ------------------------------------------------------------ errors --- */
/* `line` also carries the file number (file << 20 | line), like the interpreter */
static void fb_oops(int line) {
    int file = line >> 20, real = line & ((1 << 20) - 1);
    fflush(stdout);
    if (file > 0 && file < fb_file_count) fprintf(stderr, "Oops! %s, line %d: ", fb_file_names[file], real);
    else fprintf(stderr, "Oops! Line %d: ", real);
}

static void fb_out_of_memory(void) {
    fflush(stdout);
    fprintf(stderr, "Oops! The computer ran out of memory.\n");
    exit(1);
}

static void *fb_xmalloc(size_t n) { void *p = malloc(n ? n : 1); if (!p) fb_out_of_memory(); return p; }
static void *fb_xrealloc(void *p, size_t n) { p = realloc(p, n ? n : 1); if (!p) fb_out_of_memory(); return p; }


/* --------------------------------------------------------- basic values */
static inline FbValue fb_num(int64_t n) { FbValue v; v.k = FB_K_NUM; v.u.n = n; return v; }
static inline FbValue fb_dec(double d) { FbValue v; v.k = FB_K_DEC; v.u.d = d; return v; }
static inline FbValue fb_bool(int b) { FbValue v; v.k = FB_K_BOOL; v.u.n = 0; v.u.b = b ? 1 : 0; return v; }
static inline FbValue fb_nothing(void) { FbValue v; v.k = FB_K_NOTHING; v.u.n = 0; return v; }
static inline FbValue fb_obj(void *o) { FbValue v; v.k = FB_K_OBJ; v.u.o = (FbObj *)o; return v; }

static void *fb_alloc(size_t size, int kind) {
    FbObj *o = (FbObj *)fb_xmalloc(size);
    o->rc = 1;
    o->kind = kind;
    fb_live_objects++;
    return o;
}

static void fb_free(FbObj *o);

static inline void fb_retain(FbValue v) {
    if (v.k == FB_K_OBJ && v.u.o->rc > 0) v.u.o->rc++;
}

static inline void fb_release(FbValue v) {
    if (v.k == FB_K_OBJ && v.u.o->rc > 0 && --v.u.o->rc == 0) fb_free(v.u.o);
}

static void fb_free(FbObj *o) {
    int64_t i;
    if (o->kind == FB_O_LIST) {
        FbList *l = (FbList *)o;
        for (i = 0; i < l->len; i++) fb_release(l->items[i]);
        free(l->items);
    } else if (o->kind == FB_O_RECORD || o->kind == FB_O_VARIANT) {
        FbRecord *r = (FbRecord *)o;
        for (i = 0; i < r->n; i++) fb_release(r->f[i]);
    } else if (o->kind == FB_O_DICT) {
        FbDict *d = (FbDict *)o;
        for (i = 0; i < d->len; i++) { fb_release(d->keys[i]); fb_release(d->vals[i]); }
        free(d->keys);
        free(d->vals);
        free(d->index);
    }
    free(o);
    fb_live_objects--;
}

/* store v into *dst, keeping a reference (handles `set x to x`) */
static inline void fb_assign(FbValue *dst, FbValue v) {
    fb_retain(v);
    fb_release(*dst);
    *dst = v;
}

/* store an already-owned reference into *dst */
static inline void fb_set_owned(FbValue *dst, FbValue owned) {
    fb_release(*dst);
    *dst = owned;
}

/* ------------------------------------------------- try / if it fails ---
 * Every value the program owns (variables, owned temporaries) is listed on
 * the *root stack*. When something fails inside `try:`, the runtime releases
 * every root added since that `try` began, then longjmps back to it, so the
 * abandoned work frees exactly what it owned: no leaks, no dangling values.
 * Functions containing `try` list all their variables, which also keeps them
 * in memory (not registers) across setjmp/longjmp. */
typedef struct FbTry { jmp_buf env; struct FbTry *prev; int64_t roots; int depth; } FbTry;
static FbTry *fb_try_top = NULL;
static FbValue **fb_roots = NULL;
static int64_t fb_nroots = 0, fb_roots_cap = 0;
static FbValue fb_caught;                 /* the problem text, until `if it fails:` takes it */

static void fb_root(FbValue *v) {
    if (fb_nroots == fb_roots_cap) {
        fb_roots_cap = fb_roots_cap ? fb_roots_cap * 2 : 256;
        fb_roots = (FbValue **)fb_xrealloc(fb_roots, sizeof(FbValue *) * (size_t)fb_roots_cap);
    }
    fb_roots[fb_nroots++] = v;
}

static void fb_try_push(FbTry *t) {
    t->prev = fb_try_top;
    t->roots = fb_nroots;
    t->depth = fb_depth;
    fb_try_top = t;
}

static FbValue fb_text_n(const char *s, int64_t len);

static char *fb_vformat(const char *fmt, va_list ap) {
    va_list ap2;
    int n;
    char *p;
    va_copy(ap2, ap);
    n = vsnprintf(NULL, 0, fmt, ap2);
    va_end(ap2);
    if (n < 0) n = 0;
    p = (char *)fb_xmalloc((size_t)n + 1);
    vsnprintf(p, (size_t)n + 1, fmt, ap);
    return p;
}

static char *fb_format(const char *fmt, ...) {
    va_list ap;
    char *p;
    va_start(ap, fmt);
    p = fb_vformat(fmt, ap);
    va_end(ap);
    return p;
}

/* Report a problem (takes ownership of msg, len bytes): caught by the innermost `try`,
 * or ends the program. */
static void fb_raise_n(int line, char *msg, size_t len) {
    if (fb_try_top) {
        FbTry *t = fb_try_top;
        while (fb_nroots > t->roots) {
            FbValue *slot = fb_roots[--fb_nroots];
            FbValue old = *slot;
            *slot = fb_nothing();
            fb_release(old);
        }
        fb_depth = t->depth;
        fb_try_top = t->prev;
        fb_release(fb_caught);
        fb_caught = fb_text_n(msg, (int64_t)len);
        free(msg);
        longjmp(t->env, 1);
    }
    fb_oops(line);
    fwrite(msg, 1, len, stderr);
    fputc('\n', stderr);
    fflush(stderr);
    free(msg);
    exit(1);
}

static void fb_raise(int line, char *msg) { fb_raise_n(line, msg, strlen(msg)); }

static void fb_fail(int line, const char *fmt, ...) {
    va_list ap;
    char *m;
    va_start(ap, fmt);
    m = fb_vformat(fmt, ap);
    va_end(ap);
    fb_raise(line, m);
}

/* `fail "..."`: the program reports its own problem */
static void fb_fail_text(FbValue text, int line) {
    FbText *t = FB_TEXT(text);
    char *m = (char *)fb_xmalloc((size_t)t->len + 1);
    memcpy(m, t->data, (size_t)t->len + 1);
    fb_raise_n(line, m, (size_t)t->len);
}

static char *fb_quoted(FbValue v);

/* a message containing a value in quotes, like  I can't turn "abc" into a whole Number. */
static void fb_fail_quoted(int line, const char *fmt, FbValue v) {
    char *q = fb_quoted(v);
    char *m = fb_format(fmt, q ? q : "");
    free(q);
    fb_raise(line, m);
}

static FbValue fb_take_problem(void) {
    FbValue v = fb_caught;
    fb_caught = fb_nothing();
    return v;
}

/* --------------------------------------------------------------- text */
static int64_t fb_count_chars(const char *s, int64_t len) {
    int64_t i, n = 0;
    for (i = 0; i < len; i++) if (((unsigned char)s[i] & 0xC0) != 0x80) n++;
    return n;
}

static FbValue fb_text_n(const char *s, int64_t len) {
    FbText *t = (FbText *)fb_alloc(sizeof(FbText) + (size_t)len, FB_O_TEXT);
    if (len) memcpy(t->data, s, (size_t)len);
    t->data[len] = 0;
    t->cap = t->len = len;
    t->chars = fb_count_chars(t->data, len);
    return fb_obj(t);
}


/* Make text valid UTF-8, replacing each broken piece with U+FFFD exactly like
 * Python's bytes.decode("utf-8", "replace") (Unicode "maximal subpart" rule).
 * Used for typed input and command-line arguments, so every Text is valid UTF-8. */
static char *fb_utf8_clean(const char *src, int64_t n, int64_t *out_len) {
    const unsigned char *s = (const unsigned char *)src;
    char *out = (char *)fb_xmalloc((size_t)n * 3 + 1);
    int64_t i = 0, o = 0;
    while (i < n) {
        unsigned char c = s[i];
        int need = 0, k;
        unsigned char lo = 0x80, hi = 0xBF;
        if (c < 0x80) { out[o++] = (char)c; i++; continue; }
        if (c >= 0xC2 && c <= 0xDF) need = 1;
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; if (c == 0xE0) lo = 0xA0; if (c == 0xED) hi = 0x9F; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; if (c == 0xF0) lo = 0x90; if (c == 0xF4) hi = 0x8F; }
        if (need == 0) { memcpy(out + o, "\xEF\xBF\xBD", 3); o += 3; i++; continue; }
        for (k = 1; k <= need; k++) {
            unsigned char lo_k = k == 1 ? lo : 0x80, hi_k = k == 1 ? hi : 0xBF;
            if (i + k >= n || s[i + k] < lo_k || s[i + k] > hi_k) break;
        }
        if (k > need) { memcpy(out + o, s + i, (size_t)need + 1); o += need + 1; i += need + 1; }
        else { memcpy(out + o, "\xEF\xBF\xBD", 3); o += 3; i += k; }   /* the broken start, as one U+FFFD */
    }
    out[o] = 0;
    *out_len = o;
    return out;
}

static FbValue fb_text_clean(const char *s, int64_t n) {
    int64_t len;
    char *c = fb_utf8_clean(s, n, &len);
    FbValue t = fb_text_n(c, len);
    free(c);
    return t;
}

static FbValue fb_text_lit(const char *s, int64_t len) {
    FbValue v = fb_text_n(s, len);
    v.u.o->rc = -1;           /* literals live for the whole program */
    fb_live_objects--;
    return v;
}

/* Limit both the byte count and the allocation including the trailing NUL. */
static int64_t fb_text_sum(int64_t a, int64_t b) {
    if (a > INT64_MAX - b || (uint64_t)(a + b) > SIZE_MAX - sizeof(FbText)) fb_out_of_memory();
    return a + b;
}

static FbValue fb_concat(FbValue a, FbValue b) {
    FbText *x = FB_TEXT(a), *y = FB_TEXT(b);
    FbText *t;
    if (y->len == 0) { fb_retain(a); return a; }
    if (x->len == 0) { fb_retain(b); return b; }
    t = (FbText *)fb_alloc(sizeof(FbText) + (size_t)fb_text_sum(x->len, y->len), FB_O_TEXT);
    memcpy(t->data, x->data, (size_t)x->len);
    memcpy(t->data + x->len, y->data, (size_t)y->len);
    t->cap = t->len = x->len + y->len;
    t->data[t->len] = 0;
    t->chars = x->chars + y->chars;
    return fb_obj(t);
}

/* Only a simple variable can use this path. The suffix has already been
 * evaluated, so failure cannot leave the destination partly updated. */
static void fb_text_append(FbValue *dst, FbValue suffix) {
    FbText *x = FB_TEXT(*dst), *y = FB_TEXT(suffix);
    int self = x == y;
    int64_t need;
    if (!y->len) return;
    if (x->h.rc != 1) {  /* includes immortal literals and shared dictionary keys */
        fb_set_owned(dst, fb_concat(*dst, suffix));
        return;
    }
    need = fb_text_sum(x->len, y->len);
    if (need > x->cap) {
        int64_t cap = need;
        if (x->cap <= INT64_MAX / 2 && (uint64_t)x->cap <= (SIZE_MAX - sizeof(FbText)) / 2
            && x->cap * 2 > need) cap = x->cap * 2;
        x = (FbText *)fb_xrealloc(x, sizeof(FbText) + (size_t)cap);
        x->cap = cap;
        *dst = fb_obj(x);
        if (self) y = x;
    }
    memcpy(x->data + x->len, y->data, (size_t)y->len);
    x->chars += y->chars;
    x->len = need;
    x->data[need] = 0;
}

static int fb_text_cmp(FbValue a, FbValue b) {
    FbText *x = FB_TEXT(a), *y = FB_TEXT(b);
    int64_t n = x->len < y->len ? x->len : y->len;
    int c = n ? memcmp(x->data, y->data, (size_t)n) : 0;
    if (c) return c < 0 ? -1 : 1;
    return x->len < y->len ? -1 : (x->len > y->len ? 1 : 0);
}

static int64_t fb_utf8_len(unsigned char c) {
    if (c < 0x80) return 1;
    if ((c & 0xE0) == 0xC0) return 2;
    if ((c & 0xF0) == 0xE0) return 3;
    if ((c & 0xF8) == 0xF0) return 4;
    return 1;
}

/* ------------------------------------------------------ string builder */
typedef struct { char *p; size_t len, cap; } FbBuf;

static void fb_buf_put(FbBuf *b, const char *s, size_t n) {
    if (b->len + n + 1 > b->cap) {
        size_t cap = b->cap ? b->cap : 64;
        while (cap < b->len + n + 1) cap *= 2;
        b->p = (char *)fb_xrealloc(b->p, cap);
        b->cap = cap;
    }
    memcpy(b->p + b->len, s, n);
    b->len += n;
    b->p[b->len] = 0;
}
static void fb_buf_puts(FbBuf *b, const char *s) { fb_buf_put(b, s, strlen(s)); }

static void fb_fmt_decimal(FbBuf *b, double d) {
    char s[64];
    if (d != d) { fb_buf_puts(b, "nan"); return; }
    if (d == HUGE_VAL) { fb_buf_puts(b, "infinity"); return; }
    if (d == -HUGE_VAL) { fb_buf_puts(b, "-infinity"); return; }
    if (d == 0) { fb_buf_puts(b, "0"); return; }
    {
        int precision;
        for (precision = 15; precision <= 17; precision++) {   /* shortest exact form */
            snprintf(s, sizeof s, "%.*g", precision, d);
            if (strtod(s, NULL) == d) break;
        }
    }
    fb_buf_puts(b, s);
}

static void fb_fmt(FbBuf *b, FbValue v, int nested) {
    char s[32];
    int64_t i;
    switch (v.k) {
    case FB_K_NOTHING: fb_buf_puts(b, "nothing"); return;
    case FB_K_NUM: snprintf(s, sizeof s, "%lld", (long long)v.u.n); fb_buf_puts(b, s); return;
    case FB_K_DEC: fb_fmt_decimal(b, v.u.d); return;
    case FB_K_BOOL: fb_buf_puts(b, v.u.b ? "true" : "false"); return;
    default: break;
    }
    switch (v.u.o->kind) {
    case FB_O_TEXT: {
        FbText *t = FB_TEXT(v);
        if (!nested) { fb_buf_put(b, t->data, (size_t)t->len); return; }
        fb_buf_put(b, "\"", 1);
        for (i = 0; i < t->len; i++) {
            char c = t->data[i];
            if (c == '"') fb_buf_put(b, "\\\"", 2);
            else if (c == '\\') fb_buf_put(b, "\\\\", 2);
            else if (c == '\n') fb_buf_put(b, "\\n", 2);
            else if (c == '\t') fb_buf_put(b, "\\t", 2);
            else if (c == 0) fb_buf_put(b, "\\0", 2);
            else fb_buf_put(b, &c, 1);
        }
        fb_buf_put(b, "\"", 1);
        return;
    }
    case FB_O_LIST: {
        FbList *l = FB_LIST(v);
        fb_buf_put(b, "[", 1);
        for (i = 0; i < l->len; i++) {
            if (i) fb_buf_put(b, ", ", 2);
            fb_fmt(b, l->items[i], 1);
        }
        fb_buf_put(b, "]", 1);
        return;
    }
    case FB_O_RECORD: {
        FbRecord *r = FB_REC(v);
        fb_buf_puts(b, r->type->name);
        fb_buf_put(b, "(", 1);
        for (i = 0; i < r->n; i++) {
            if (i) fb_buf_put(b, ", ", 2);
            fb_buf_puts(b, r->type->names[i]);
            fb_buf_put(b, ": ", 2);
            fb_fmt(b, r->f[i], 1);
        }
        fb_buf_put(b, ")", 1);
        return;
    }
    case FB_O_DICT: {
        FbDict *d = FB_DICT(v);
        fb_buf_put(b, "{", 1);
        for (i = 0; i < d->len; i++) {
            if (i) fb_buf_put(b, ", ", 2);
            fb_fmt(b, d->keys[i], 1);
            fb_buf_put(b, ": ", 2);
            fb_fmt(b, d->vals[i], 1);
        }
        fb_buf_put(b, "}", 1);
        return;
    }
    case FB_O_VARIANT: {
        FbRecord *r = FB_REC(v);
        fb_buf_puts(b, r->type->names[r->tag]);
        if (r->n == 0) return;
        fb_buf_put(b, "(", 1);
        for (i = 0; i < r->n; i++) {
            if (i) fb_buf_put(b, ", ", 2);
            fb_fmt(b, r->f[i], 1);
        }
        fb_buf_put(b, ")", 1);
        return;
    }
    }
}

static FbValue fb_to_text(FbValue v) {
    FbBuf b = {0, 0, 0};
    FbValue t;
    if (v.k == FB_K_OBJ && v.u.o->kind == FB_O_TEXT) { fb_retain(v); return v; }
    fb_fmt(&b, v, 0);
    t = fb_text_n(b.p ? b.p : "", (int64_t)b.len);
    free(b.p);
    return t;
}

static void fb_print(FbValue v, int newline) {
    if (v.k == FB_K_OBJ && v.u.o->kind == FB_O_TEXT) {
        fwrite(FB_TEXT(v)->data, 1, (size_t)FB_TEXT(v)->len, stdout);
    } else if (v.k != FB_K_NOTHING) {
        FbBuf b = {0, 0, 0};
        fb_fmt(&b, v, 0);
        if (b.p) fwrite(b.p, 1, b.len, stdout);
        free(b.p);
    }
    if (newline) fputc('\n', stdout);
}

/* quoted form of a text, for error messages */
static char *fb_quoted(FbValue v) {
    FbBuf b = {0, 0, 0};
    fb_fmt(&b, v, 1);
    return b.p;
}

/* -------------------------------------------------------- whole numbers */
static void fb_overflow(int line) {
    fb_fail(line, "This number got too big for a Number (the limit is 9223372036854775807).");
}

static inline int64_t fb_add_i(int64_t a, int64_t b, int line) {
    if ((b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN - b)) fb_overflow(line);
    return a + b;
}
static inline int64_t fb_sub_i(int64_t a, int64_t b, int line) {
    if ((b < 0 && a > INT64_MAX + b) || (b > 0 && a < INT64_MIN + b)) fb_overflow(line);
    return a - b;
}
static inline int64_t fb_mul_i(int64_t a, int64_t b, int line) {
#if defined(__GNUC__) || defined(__clang__)
    int64_t r;
    if (__builtin_mul_overflow(a, b, &r)) fb_overflow(line);
    return r;
#else
    if (a > 0) {
        if (b > 0) { if (a > INT64_MAX / b) fb_overflow(line); }
        else if (b < INT64_MIN / a) fb_overflow(line);
    } else if (a < 0) {
        if (b > 0) { if (a < INT64_MIN / b) fb_overflow(line); }
        else if (b != 0 && a < INT64_MAX / b) fb_overflow(line);
    }
    return a * b;
#endif
}
static inline int64_t fb_neg_i(int64_t a, int line) {
    if (a == INT64_MIN) fb_overflow(line);
    return -a;
}
static inline int64_t fb_mod_i(int64_t a, int64_t b, int line) {
    int64_t r;
    if (b == 0) fb_fail(line, "You can't divide by zero (mod 0 has no answer).");
    if (b == -1) return 0;
    r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}
static inline double fb_div_d(double a, double b, int line) {
    if (b == 0) fb_fail(line, "You can't divide by zero.");
    return a / b;
}
static int64_t fb_abs_i(int64_t a, int line) { return a < 0 ? fb_neg_i(a, line) : a; }
static int64_t fb_power_i(int64_t a, int64_t b, int line) {
    int64_t result = 1, base = a;
    if (b < 0) fb_fail(line, "power(...) with whole Numbers needs an exponent of 0 or more. Use a Decimal (like 2.0) for fractions.");
    while (b > 0) {
        if (b & 1) result = fb_mul_i(result, base, line);
        b >>= 1;
        if (b) base = fb_mul_i(base, base, line);
    }
    return result;
}
static int64_t fb_to_whole(double d, int how, int line) {
    double r;
    if (d != d || d == HUGE_VAL || d == -HUGE_VAL) goto bad;
    r = how == 0 ? floor(d) : how == 1 ? ceil(d) : (d >= 0 ? floor(d) + ((d - floor(d)) >= 0.5 ? 1 : 0)
                                                           : -(floor(-d) + ((-d - floor(-d)) >= 0.5 ? 1 : 0)));
    if (!(r >= -9223372036854775808.0 && r < 9223372036854775808.0)) goto bad;
    return (int64_t)r;
bad:
    fb_fail(line, "This Decimal is too big (or not a number) to turn into a whole Number.");
    return 0;
}
static double fb_sqrt(double d, int line) {
    if (d < 0) fb_fail(line, "You can't take the square root of a negative number.");
    return sqrt(d);
}

/* --------------------------------------------------------------- lists */
/* Private append-only Number lists never reach tagged list operations.
 * Header and payload share a single allocation, released by fb_free's final free. */
typedef struct FbNumbers { FbObj h; int64_t len, cap; int64_t items[]; } FbNumbers;
#define FB_NUMBERS(v) ((FbNumbers *)(v).u.o)

static FbValue fb_numbers_new(void) {
    FbNumbers *a = (FbNumbers *)fb_alloc(sizeof(FbNumbers) + sizeof(int64_t), FB_O_NUMBERS);
    a->len = 0;
    a->cap = 1;
    return fb_obj(a);
}

static inline void fb_numbers_push(FbValue *owner, int64_t value) {
    FbNumbers *a = FB_NUMBERS(*owner);
    if (a->len == a->cap) {
        int64_t cap;
        if ((uint64_t)a->cap > (SIZE_MAX - sizeof(FbNumbers)) / (2 * sizeof(int64_t)))
            fb_out_of_memory();
        cap = a->cap * 2;
        a = (FbNumbers *)fb_xrealloc(a, sizeof(FbNumbers) + (size_t)cap * sizeof(int64_t));
        a->cap = cap;
        *owner = fb_obj(a);
    }
    a->items[a->len++] = value;
}

static FbValue fb_list_new(int64_t cap) {
    FbList *l = (FbList *)fb_alloc(sizeof(FbList), FB_O_LIST);
    l->len = 0;
    l->cap = cap > 0 ? cap : 0;
    l->items = l->cap ? (FbValue *)fb_xmalloc(sizeof(FbValue) * (size_t)l->cap) : NULL;
    return fb_obj(l);
}

static void fb_list_reserve(FbList *l, int64_t need) {
    if (need > l->cap) {
        int64_t cap = l->cap ? l->cap : 4;
        while (cap < need) cap *= 2;
        l->items = (FbValue *)fb_xrealloc(l->items, sizeof(FbValue) * (size_t)cap);
        l->cap = cap;
    }
}

/* copy-on-write: make sure *p is a list nobody else is looking at */
static FbList *fb_list_mut(FbValue *p) {
    FbList *l = FB_LIST(*p);
    if (l->h.rc != 1) {
        int64_t i;
        FbValue c = fb_list_new(l->len);
        FbList *n = FB_LIST(c);
        for (i = 0; i < l->len; i++) { n->items[i] = l->items[i]; fb_retain(l->items[i]); }
        n->len = l->len;
        fb_release(*p);
        *p = c;
        return n;
    }
    return l;
}

static void fb_list_push_owned(FbValue *p, FbValue owned) {
    FbList *l = fb_list_mut(p);
    fb_list_reserve(l, l->len + 1);
    l->items[l->len++] = owned;
}

static void fb_list_push(FbValue *p, FbValue v) {
    fb_retain(v);
    fb_list_push_owned(p, v);
}

static void fb_bad_index(int64_t i, int64_t n, int line) {
    if (i < 1) fb_fail(line, "There is no item %lld. Positions start at 1, so the first item is item 1.", (long long)i);
    if (n == 0) fb_fail(line, "You asked for item %lld, but the list is empty.", (long long)i);
    fb_fail(line, "You asked for item %lld, but the list only has %lld item%s.", (long long)i, (long long)n, n != 1 ? "s" : "");
}

static inline FbValue fb_list_get(FbValue v, int64_t i, int line) {     /* borrowed */
    FbList *l = FB_LIST(v);
    if (i < 1 || i > l->len) fb_bad_index(i, l->len, line);
    return l->items[i - 1];
}

static FbValue *fb_list_slot(FbValue *p, int64_t i, int line) {
    FbList *l = FB_LIST(*p);
    if (i < 1 || i > l->len) fb_bad_index(i, l->len, line);
    l = fb_list_mut(p);
    return &l->items[i - 1];
}

static void fb_list_remove_at(FbValue *p, int64_t i, int line) {
    FbList *l = FB_LIST(*p);
    if (i < 1 || i > l->len) fb_bad_index(i, l->len, line);
    l = fb_list_mut(p);
    fb_release(l->items[i - 1]);
    memmove(&l->items[i - 1], &l->items[i], sizeof(FbValue) * (size_t)(l->len - i));
    l->len--;
}

static int fb_equal(FbValue a, FbValue b);

static void fb_list_remove_value(FbValue *p, FbValue v) {
    FbList *l = FB_LIST(*p);
    int64_t i;
    for (i = 0; i < l->len; i++) {
        if (fb_equal(l->items[i], v)) { fb_list_remove_at(p, i + 1, 0); return; }
    }
}

static FbValue fb_list_concat(FbValue a, FbValue b) {
    FbList *x = FB_LIST(a), *y = FB_LIST(b);
    FbValue c = fb_list_new(x->len + y->len);
    FbList *n = FB_LIST(c);
    int64_t i;
    for (i = 0; i < x->len; i++) { n->items[n->len++] = x->items[i]; fb_retain(x->items[i]); }
    for (i = 0; i < y->len; i++) { n->items[n->len++] = y->items[i]; fb_retain(y->items[i]); }
    return c;
}


/* -------------------------------------------------------- dictionaries */
static uint64_t fb_hash(FbValue k) {
    uint64_t h;
    if (k.k == FB_K_NUM) {                       /* splitmix64 finalizer */
        h = (uint64_t)k.u.n + 0x9E3779B97F4A7C15ULL;
        h = (h ^ (h >> 30)) * 0xBF58476D1CE4E5B9ULL;
        h = (h ^ (h >> 27)) * 0x94D049BB133111EBULL;
        return h ^ (h >> 31);
    } else {                                     /* FNV-1a over the text's bytes */
        FbText *t = FB_TEXT(k);
        int64_t i;
        h = 1469598103934665603ULL;
        for (i = 0; i < t->len; i++) { h ^= (unsigned char)t->data[i]; h *= 1099511628211ULL; }
        return h;
    }
}

static int fb_key_equal(FbValue a, FbValue b) {
    if (a.k == FB_K_NUM) return b.k == FB_K_NUM && a.u.n == b.u.n;
    return b.k == FB_K_OBJ && fb_text_cmp(a, b) == 0;
}

static FbValue fb_dict_new(int64_t cap) {
    FbDict *d = (FbDict *)fb_alloc(sizeof(FbDict), FB_O_DICT);
    d->len = 0;
    d->cap = cap > 0 ? cap : 0;
    d->keys = d->cap ? (FbValue *)fb_xmalloc(sizeof(FbValue) * (size_t)d->cap) : NULL;
    d->vals = d->cap ? (FbValue *)fb_xmalloc(sizeof(FbValue) * (size_t)d->cap) : NULL;
    d->icap = 0;
    d->index = NULL;
    return fb_obj(d);
}

static void fb_dict_reindex(FbDict *d) {
    int64_t need = 8, i;
    while (need < d->cap * 2) need *= 2;
    free(d->index);
    d->icap = need;
    d->index = (int64_t *)fb_xmalloc(sizeof(int64_t) * (size_t)need);
    memset(d->index, 0, sizeof(int64_t) * (size_t)need);
    for (i = 0; i < d->len; i++) {
        uint64_t s = fb_hash(d->keys[i]) & (uint64_t)(need - 1);
        while (d->index[s]) s = (s + 1) & (uint64_t)(need - 1);
        d->index[s] = i + 1;
    }
}

/* position of key, or -1 */
static int64_t fb_dict_find(FbDict *d, FbValue key) {
    uint64_t s;
    if (d->len == 0) return -1;
    if (!d->index) fb_dict_reindex(d);
    s = fb_hash(key) & (uint64_t)(d->icap - 1);
    while (d->index[s]) {
        int64_t pos = d->index[s] - 1;
        if (fb_key_equal(d->keys[pos], key)) return pos;
        s = (s + 1) & (uint64_t)(d->icap - 1);
    }
    return -1;
}

/* copy-on-write: make sure *p is a dictionary nobody else is looking at */
static FbDict *fb_dict_mut(FbValue *p) {
    FbDict *d = FB_DICT(*p);
    if (d->h.rc != 1) {
        int64_t i;
        FbValue c = fb_dict_new(d->len);
        FbDict *n = FB_DICT(c);
        for (i = 0; i < d->len; i++) {
            n->keys[i] = d->keys[i]; fb_retain(d->keys[i]);
            n->vals[i] = d->vals[i]; fb_retain(d->vals[i]);
        }
        n->len = d->len;
        fb_release(*p);
        *p = c;
        return n;
    }
    return d;
}

static void fb_missing_key(FbValue key, int line) {
    fb_fail_quoted(line, "There is no %s in this dictionary.", key);
}

static inline int64_t fb_dict_position(FbValue v, FbValue key, int line) {
    int64_t pos = fb_dict_find(FB_DICT(v), key);
    if (pos < 0) fb_missing_key(key, line);
    return pos;
}

static inline FbValue fb_dict_get(FbValue v, FbValue key, int line) {     /* borrowed */
    return FB_DICT(v)->vals[fb_dict_position(v, key, line)];
}

static int fb_dict_has(FbValue v, FbValue key) { return fb_dict_find(FB_DICT(v), key) >= 0; }

/* slot for key's value; with `create`, a missing key is added (holding nothing until it's set) */
static FbValue *fb_dict_slot(FbValue *p, FbValue key, int create, int line) {
    FbDict *d = FB_DICT(*p);
    int64_t pos = fb_dict_find(d, key);
    if (pos < 0 && !create) fb_missing_key(key, line);
    d = fb_dict_mut(p);
    if (pos >= 0) return &d->vals[pos];
    if (d->len + 1 > d->cap) {
        int64_t cap = d->cap ? d->cap * 2 : 4;
        d->keys = (FbValue *)fb_xrealloc(d->keys, sizeof(FbValue) * (size_t)cap);
        d->vals = (FbValue *)fb_xrealloc(d->vals, sizeof(FbValue) * (size_t)cap);
        d->cap = cap;
        free(d->index);
        d->index = NULL;
    }
    d->keys[d->len] = key;
    fb_retain(key);
    d->vals[d->len] = fb_nothing();
    d->len++;
    if (d->index) {
        uint64_t s = fb_hash(key) & (uint64_t)(d->icap - 1);
        while (d->index[s]) s = (s + 1) & (uint64_t)(d->icap - 1);
        d->index[s] = d->len;
    }
    return &d->vals[d->len - 1];
}

static void fb_dict_put(FbValue *p, FbValue key, FbValue v) {      /* both borrowed */
    FbValue *slot = fb_dict_slot(p, key, 1, 0);
    fb_retain(v);
    fb_release(*slot);
    *slot = v;
}

static void fb_dict_remove(FbValue *p, FbValue key) {
    FbDict *d = FB_DICT(*p);
    int64_t pos = fb_dict_find(d, key);
    if (pos < 0) return;
    d = fb_dict_mut(p);
    fb_release(d->keys[pos]);
    fb_release(d->vals[pos]);
    memmove(&d->keys[pos], &d->keys[pos + 1], sizeof(FbValue) * (size_t)(d->len - pos - 1));
    memmove(&d->vals[pos], &d->vals[pos + 1], sizeof(FbValue) * (size_t)(d->len - pos - 1));
    d->len--;
    free(d->index);           /* positions moved: rebuilt on the next lookup */
    d->index = NULL;
}

static FbValue fb_dict_list(FbValue v, int vals) {      /* keys(d) / values(d) */
    FbDict *d = FB_DICT(v);
    FbValue c = fb_list_new(d->len);
    FbList *l = FB_LIST(c);
    int64_t i;
    for (i = 0; i < d->len; i++) {
        l->items[i] = vals ? d->vals[i] : d->keys[i];
        fb_retain(l->items[i]);
    }
    l->len = d->len;
    return c;
}

static int fb_compare(const FbValue *a, const FbValue *b) {
    if (a->k == FB_K_NUM) return a->u.n < b->u.n ? -1 : a->u.n > b->u.n;
    if (a->k == FB_K_DEC) return a->u.d < b->u.d ? -1 : a->u.d > b->u.d;
    return fb_text_cmp(*a, *b);
}

/* stable merge sort (same order as the interpreter's sort) */
static void fb_merge_sort(FbValue *v, FbValue *tmp, int64_t n) {
    int64_t mid, i, j, k;
    if (n < 2) return;
    mid = n / 2;
    fb_merge_sort(v, tmp, mid);
    fb_merge_sort(v + mid, tmp, n - mid);
    i = 0; j = mid; k = 0;
    while (i < mid && j < n) tmp[k++] = fb_compare(&v[j], &v[i]) < 0 ? v[j++] : v[i++];
    while (i < mid) tmp[k++] = v[i++];
    while (j < n) tmp[k++] = v[j++];
    memcpy(v, tmp, sizeof(FbValue) * (size_t)n);
}

static void fb_list_sort(FbValue *p) {
    FbList *l = fb_list_mut(p);
    FbValue *tmp;
    if (l->len < 2) return;
    tmp = (FbValue *)fb_xmalloc(sizeof(FbValue) * (size_t)l->len);
    fb_merge_sort(l->items, tmp, l->len);
    free(tmp);
}

static void fb_list_reverse(FbValue *p) {
    FbList *l = fb_list_mut(p);
    int64_t i, j;
    for (i = 0, j = l->len - 1; i < j; i++, j--) { FbValue t = l->items[i]; l->items[i] = l->items[j]; l->items[j] = t; }
}

static FbValue fb_text_chars(FbValue v) {           /* "abc" -> ["a", "b", "c"] */
    FbText *t = FB_TEXT(v);
    FbValue c = fb_list_new(t->chars);
    FbList *l = FB_LIST(c);
    int64_t i = 0;
    while (i < t->len) {
        int64_t n = fb_utf8_len((unsigned char)t->data[i]);
        if (i + n > t->len) n = t->len - i;
        l->items[l->len++] = fb_text_n(t->data + i, n);
        i += n;
    }
    return c;
}

static FbValue fb_text_at(FbValue v, int64_t idx, int line) {   /* owned */
    FbText *t = FB_TEXT(v);
    int64_t i = 0, k = 1;
    if (idx < 1) fb_fail(line, "There is no letter %lld. Positions start at 1, so the first letter is letter 1.", (long long)idx);
    if (idx > t->chars) fb_fail(line, "You asked for letter %lld, but the text only has %lld letter%s.", (long long)idx, (long long)t->chars, t->chars != 1 ? "s" : "");
    while (i < t->len) {
        int64_t n = fb_utf8_len((unsigned char)t->data[i]);
        if (i + n > t->len) n = t->len - i;
        if (k == idx) return fb_text_n(t->data + i, n);
        i += n;
        k++;
    }
    return fb_text_n("", 0);
}

static inline int64_t fb_length(FbValue v) {
    if (v.u.o->kind == FB_O_TEXT) return FB_TEXT(v)->chars;
    if (v.u.o->kind == FB_O_DICT) return FB_DICT(v)->len;
    return FB_LIST(v)->len;
}

/* ---------------------------------------------------- records / enums */
static FbValue fb_record_new(const FbType *type, int kind, int tag, int64_t n) {
    FbRecord *r = (FbRecord *)fb_alloc(sizeof(FbRecord) + sizeof(FbValue) * (size_t)(n > 0 ? n - 1 : 0), kind);
    int64_t i;
    r->type = type;
    r->tag = tag;
    r->n = n;
    for (i = 0; i < n; i++) r->f[i] = fb_nothing();
    return fb_obj(r);
}
#define fb_struct_new(type, n) fb_record_new((type), FB_O_RECORD, 0, (n))
#define fb_variant_new(type, tag, n) fb_record_new((type), FB_O_VARIANT, (tag), (n))

static inline void fb_init_field(FbValue r, int64_t i, FbValue v) { fb_retain(v); FB_REC(r)->f[i] = v; }
static inline FbValue fb_field(FbValue r, int64_t i) { return FB_REC(r)->f[i]; }   /* borrowed */
static inline int fb_tag(FbValue r) { return FB_REC(r)->tag; }

static FbValue *fb_field_slot(FbValue *p, int64_t i) {
    FbRecord *r = FB_REC(*p);
    if (r->h.rc != 1) {
        int64_t j;
        FbValue c = fb_record_new(r->type, r->h.kind, r->tag, r->n);
        for (j = 0; j < r->n; j++) fb_init_field(c, j, r->f[j]);
        fb_release(*p);
        *p = c;
        r = FB_REC(c);
    }
    return &r->f[i];
}

/* ----------------------------------------------------------- equality */
static int fb_equal(FbValue a, FbValue b) {
    int64_t i;
    if (a.k != b.k) return 0;
    switch (a.k) {
    case FB_K_NOTHING: return 1;
    case FB_K_NUM: return a.u.n == b.u.n;
    case FB_K_DEC: return a.u.d == b.u.d;
    case FB_K_BOOL: return a.u.b == b.u.b;
    default: break;
    }
    if (a.u.o == b.u.o) {
        if (a.u.o->kind != FB_O_LIST && a.u.o->kind != FB_O_RECORD && a.u.o->kind != FB_O_VARIANT) return 1;
    }
    if (a.u.o->kind != b.u.o->kind) return 0;
    switch (a.u.o->kind) {
    case FB_O_DICT: {          /* same keys with equal values; order doesn't matter */
        FbDict *x = FB_DICT(a), *y = FB_DICT(b);
        if (x->len != y->len) return 0;
        for (i = 0; i < x->len; i++) {
            int64_t pos = fb_dict_find(y, x->keys[i]);
            if (pos < 0 || !fb_equal(x->vals[i], y->vals[pos])) return 0;
        }
        return 1;
    }
    case FB_O_TEXT: return fb_text_cmp(a, b) == 0;
    case FB_O_LIST: {
        FbList *x = FB_LIST(a), *y = FB_LIST(b);
        if (x->len != y->len) return 0;
        for (i = 0; i < x->len; i++) if (!fb_equal(x->items[i], y->items[i])) return 0;
        return 1;
    }
    default: {
        FbRecord *x = FB_REC(a), *y = FB_REC(b);
        if (x->type != y->type || x->tag != y->tag || x->n != y->n) return 0;
        for (i = 0; i < x->n; i++) if (!fb_equal(x->f[i], y->f[i])) return 0;
        return 1;
    }
    }
}

/* UTF-8 is valid, so a nonempty match always begins at a character boundary. */
static int64_t fb_match_offset(FbText *t, FbText *part, int64_t start) {
    int64_t i;
    for (i = start; i <= t->len - part->len; i++)
        if (memcmp(t->data + i, part->data, (size_t)part->len) == 0) return i;
    return -1;
}

static FbValue fb_piece(FbValue v, int64_t start, int64_t count, int line) {
    FbText *t = FB_TEXT(v);
    int64_t i = 0, first;
    if (start < 1) fb_fail(line, "Positions start at 1. Give piece a starting position of 1 or more.");
    if (count < 0) fb_fail(line, "Give piece a count of 0 or more.");
    if (start > t->chars || !count) return fb_text_n("", 0);
    while (--start) i += fb_utf8_len((unsigned char)t->data[i]);
    first = i;
    while (i < t->len && count-- > 0) i += fb_utf8_len((unsigned char)t->data[i]);
    return fb_text_n(t->data + first, i - first);
}

static int64_t fb_find(FbValue v, FbValue part) {
    FbText *t = FB_TEXT(v);
    int64_t i = fb_match_offset(t, FB_TEXT(part), 0);
    return i < 0 ? 0 : 1 + fb_count_chars(t->data, i);
}

static int fb_edge(FbValue v, FbValue part, int end) {
    FbText *t = FB_TEXT(v), *p = FB_TEXT(part);
    return p->len <= t->len && memcmp(t->data + (end ? t->len - p->len : 0),
                                      p->data, (size_t)p->len) == 0;
}

static FbValue fb_replace(FbValue v, FbValue old, FbValue replacement, int line) {
    FbText *t = FB_TEXT(v), *p = FB_TEXT(old), *r = FB_TEXT(replacement);
    FbBuf b = {0, 0, 0};
    int64_t start = 0, i;
    FbValue result;
    if (!p->len) fb_fail(line, "Give replace a non-empty text to look for.");
    while ((i = fb_match_offset(t, p, start)) >= 0) {
        fb_buf_put(&b, t->data + start, (size_t)(i - start));
        fb_buf_put(&b, r->data, (size_t)r->len);
        start = i + p->len;
    }
    fb_buf_put(&b, t->data + start, (size_t)(t->len - start));
    result = fb_text_n(b.p ? b.p : "", (int64_t)b.len);
    free(b.p);
    return result;
}

static int fb_contains(FbValue hay, FbValue needle) {
    if (hay.u.o->kind == FB_O_TEXT) {
        return fb_match_offset(FB_TEXT(hay), FB_TEXT(needle), 0) >= 0;
    } else {
        FbList *l = FB_LIST(hay);
        int64_t i;
        for (i = 0; i < l->len; i++) if (fb_equal(l->items[i], needle)) return 1;
        return 0;
    }
}

/* --------------------------------------------------------- text tools */
static int fb_is_ws(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f'; }

static FbValue fb_trim(FbValue v) {
    FbText *t = FB_TEXT(v);
    int64_t a = 0, b = t->len;
    while (a < b && fb_is_ws(t->data[a])) a++;
    while (b > a && fb_is_ws(t->data[b - 1])) b--;
    return fb_text_n(t->data + a, b - a);
}

static FbValue fb_case(FbValue v, int upper) {
    FbText *t = FB_TEXT(v);
    FbValue r = fb_text_n(t->data, t->len);
    char *d = FB_TEXT(r)->data;
    int64_t i;
    for (i = 0; i < t->len; i++) {
        if (upper && d[i] >= 'a' && d[i] <= 'z') d[i] = (char)(d[i] - 32);
        else if (!upper && d[i] >= 'A' && d[i] <= 'Z') d[i] = (char)(d[i] + 32);
    }
    return r;
}

static FbValue fb_split(FbValue v, FbValue sep) {
    FbText *t = FB_TEXT(v), *s = FB_TEXT(sep);
    FbValue out;
    int64_t i = 0, start = 0;
    if (s->len == 0) return fb_text_chars(v);
    out = fb_list_new(4);
    while (i + s->len <= t->len) {
        if (memcmp(t->data + i, s->data, (size_t)s->len) == 0) {
            fb_list_push_owned(&out, fb_text_n(t->data + start, i - start));
            i += s->len;
            start = i;
        } else {
            i++;
        }
    }
    fb_list_push_owned(&out, fb_text_n(t->data + start, t->len - start));
    return out;
}

static FbValue fb_join(FbValue list, FbValue sep) {
    FbList *l = FB_LIST(list);
    FbText *s = FB_TEXT(sep);
    FbBuf b = {0, 0, 0};
    FbValue r;
    int64_t i;
    for (i = 0; i < l->len; i++) {
        if (i) fb_buf_put(&b, s->data, (size_t)s->len);
        fb_buf_put(&b, FB_TEXT(l->items[i])->data, (size_t)FB_TEXT(l->items[i])->len);
    }
    r = fb_text_n(b.p ? b.p : "", (int64_t)b.len);
    free(b.p);
    return r;
}

static FbValue fb_decimals(double d, int64_t places, int line) {
    char s[400];
    int i, nonzero = 0;
    if (places < 0 || places > 20) fb_fail(line, "decimals(...) can show 0 to 20 decimal places, not %lld.", (long long)places);
    if (d != d || d == HUGE_VAL || d == -HUGE_VAL) {
        FbBuf b = {0, 0, 0};
        FbValue t;
        fb_fmt_decimal(&b, d);
        t = fb_text_n(b.p, (int64_t)b.len);
        free(b.p);
        return t;
    }
    {
        /* Same algorithm as decimals_text() in interpreter.py: round the
         * shortest printed form, halves away from zero, using digit strings. */
        char digits[32], *r, *out;
        int neg = d < 0, nd = 0, p, exp = 0, k, len, intlen;
        double a = neg ? -d : d;
        FbValue t;
        if (a == 0) { digits[0] = '0'; nd = 1; }
        else {
            char *e;
            for (p = 14; p <= 16; p++) {
                snprintf(s, sizeof s, "%.*e", p, a);
                if (strtod(s, NULL) == a) break;
            }
            e = strchr(s, 'e');
            exp = atoi(e + 1);
            for (i = 0; s + i < e; i++) if (s[i] != '.') digits[nd++] = s[i];
            while (nd > 1 && digits[nd - 1] == '0') nd--;
        }
        k = exp + 1 + (int)places;
        len = (k > 0 ? k : 1) + 1;                       /* room for a carry */
        if (len < (int)places + 1) len = (int)places + 1;
        r = (char *)fb_xmalloc((size_t)len + 2);
        if (k <= 0) {
            r[0] = (k == 0 && digits[0] >= '5') ? '1' : '0';
            len = 1;
        } else if (k >= nd) {
            memcpy(r, digits, (size_t)nd);
            memset(r + nd, '0', (size_t)(k - nd));
            len = k;
        } else {
            memcpy(r, digits, (size_t)k);
            len = k;
            if (digits[k] >= '5') {
                int j = k - 1;
                while (j >= 0 && r[j] == '9') { r[j] = '0'; j--; }
                if (j >= 0) r[j]++;
                else { memmove(r + 1, r, (size_t)len); r[0] = '1'; len++; }
            }
        }
        if (len < (int)places + 1) {                     /* pad with leading zeros */
            int pad = (int)places + 1 - len;
            memmove(r + pad, r, (size_t)len);
            memset(r, '0', (size_t)pad);
            len += pad;
        }
        intlen = len - (int)places;
        out = (char *)fb_xmalloc((size_t)len + 3);
        p = 0;
        for (i = 0; i < len; i++) if (r[i] != '0') nonzero = 1;
        if (neg && nonzero) out[p++] = '-';
        memcpy(out + p, r, (size_t)intlen); p += intlen;
        if (places) { out[p++] = '.'; memcpy(out + p, r + intlen, (size_t)places); p += (int)places; }
        t = fb_text_n(out, p);
        free(r);
        free(out);
        return t;
    }
}

static int fb_parse_whole(const char *s, int64_t len, int64_t *out) {
    int64_t a = 0, b = len, i;
    int neg = 0;
    uint64_t acc = 0, limit;
    while (a < b && fb_is_ws(s[a])) a++;
    while (b > a && fb_is_ws(s[b - 1])) b--;
    if (a < b && (s[a] == '+' || s[a] == '-')) { neg = s[a] == '-'; a++; }
    if (a >= b) return 0;
    limit = neg ? (uint64_t)INT64_MAX + 1u : (uint64_t)INT64_MAX;
    for (i = a; i < b; i++) {
        if (s[i] < '0' || s[i] > '9') return 0;
        if (acc > (limit - (uint64_t)(s[i] - '0')) / 10u) return 0;
        acc = acc * 10u + (uint64_t)(s[i] - '0');
    }
    *out = neg ? (int64_t)(0u - acc) : (int64_t)acc;
    return 1;
}

static int fb_parse_decimal(const char *s, int64_t len, double *out) {
    int64_t a = 0, b = len, i, digits = 0;
    char *copy;
    while (a < b && fb_is_ws(s[a])) a++;
    while (b > a && fb_is_ws(s[b - 1])) b--;
    i = a;
    if (i < b && (s[i] == '+' || s[i] == '-')) i++;
    while (i < b && s[i] >= '0' && s[i] <= '9') { i++; digits++; }
    if (i < b && s[i] == '.') { i++; while (i < b && s[i] >= '0' && s[i] <= '9') { i++; digits++; } }
    if (!digits) return 0;
    if (i < b && (s[i] == 'e' || s[i] == 'E')) {
        int64_t ed = 0;
        i++;
        if (i < b && (s[i] == '+' || s[i] == '-')) i++;
        while (i < b && s[i] >= '0' && s[i] <= '9') { i++; ed++; }
        if (!ed) return 0;
    }
    if (i != b) return 0;
    copy = (char *)fb_xmalloc((size_t)(b - a + 1));
    memcpy(copy, s + a, (size_t)(b - a));
    copy[b - a] = 0;
    *out = strtod(copy, NULL);
    free(copy);
    return 1;
}

static int64_t fb_to_number(FbValue v, int line) {
    int64_t r;
    if (!fb_parse_whole(FB_TEXT(v)->data, FB_TEXT(v)->len, &r))
        fb_fail_quoted(line, "I can't turn %s into a whole Number.", v);
    return r;
}

static double fb_to_decimal(FbValue v, int line) {
    double r;
    if (!fb_parse_decimal(FB_TEXT(v)->data, FB_TEXT(v)->len, &r))
        fb_fail_quoted(line, "I can't turn %s into a Decimal.", v);
    return r;
}

/* --------------------------------------------------------------- input */
static char *fb_read_line(int64_t *len_out) {
    FbBuf b = {0, 0, 0};
    int c, got = 0;
    while ((c = fgetc(stdin)) != EOF) {
        char ch = (char)c;
        got = 1;
        if (ch == '\n') break;
        fb_buf_put(&b, &ch, 1);
    }
    if (!got) { free(b.p); return NULL; }
    if (b.len && b.p[b.len - 1] == '\r') b.p[--b.len] = 0;
    if (!b.p) { b.p = (char *)fb_xmalloc(1); b.p[0] = 0; }
    *len_out = (int64_t)b.len;
    return b.p;
}

static void fb_show_prompt(FbValue prompt) {
    if (prompt.k == FB_K_OBJ) {
        FbText *t = FB_TEXT(prompt);
        if (t->len) {
            fwrite(t->data, 1, (size_t)t->len, stdout);
            if (t->data[t->len - 1] != ' ' && t->data[t->len - 1] != '\n') fputc(' ', stdout);
        }
    }
    fflush(stdout);
}

static FbValue fb_ask(FbValue prompt, int kind, int line) {   /* 0 text, 1 number, 2 decimal */
    for (;;) {
        int64_t len = 0;
        char *s;
        fb_show_prompt(prompt);
        s = fb_read_line(&len);
        if (!s) fb_fail(line, "There was no more input to read.");
        if (kind == 0) { FbValue t = fb_text_clean(s, len); free(s); return t; }
        if (kind == 1) {
            int64_t n;
            if (fb_parse_whole(s, len, &n)) { free(s); return fb_num(n); }
            fputs("Please type a whole number, like 42.\n", stdout);
        } else {
            double d;
            if (fb_parse_decimal(s, len, &d)) { free(s); return fb_dec(d); }
            fputs("Please type a number, like 3.5.\n", stdout);
        }
        free(s);
    }
}

/* -------------------------------------------------------------- random */
static uint64_t fb_next_random(void) {
    uint64_t z = (fb_rng_state += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

static int64_t fb_random(int64_t lo, int64_t hi, int line) {
    uint64_t span, r;
    if (lo > hi) fb_fail(line, "A random number from %lld to %lld is impossible: the first number must not be bigger.", (long long)lo, (long long)hi);
    span = (uint64_t)hi - (uint64_t)lo + 1u;
    r = fb_next_random();
    if (span == 0) return (int64_t)r;
    return (int64_t)((uint64_t)lo + r % span);
}

/* ------------------------------------------------------------ lifetime */
static void fb_enter(const char *name, int line) {
    if (++fb_depth > FB_MAX_DEPTH)
        fb_fail(line, "Functions called each other more than %d times deep. Does '%s' keep calling itself without stopping?", FB_MAX_DEPTH, name);
}


/* ------------------------------------------------------ files / system */
#include <errno.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <shellapi.h>
#if defined(_MSC_VER)
#pragma comment(lib, "shell32.lib")
#endif
static wchar_t *fb_wide(const char *s) {           /* UTF-8 -> UTF-16 for Windows file APIs */
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t *w = (wchar_t *)fb_xmalloc(sizeof(wchar_t) * (size_t)(n > 0 ? n : 1));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n)) w[0] = 0;
    return w;
}
#endif

/* Text values may contain a zero byte, which can never be part of a real file name. */
static int fb_path_ok(FbValue path) { return memchr(FB_TEXT(path)->data, 0, (size_t)FB_TEXT(path)->len) == NULL; }

static FILE *fb_fopen(FbValue path, const char *mode) {
    if (!fb_path_ok(path) || FB_TEXT(path)->len == 0) { errno = ENOENT; return NULL; }   /* "" is never a file */
#ifdef _WIN32
    {
        wchar_t *p = fb_wide(FB_TEXT(path)->data), *m = fb_wide(mode);
        FILE *f = _wfopen(p, m);
        free(p);
        free(m);
        return f;
    }
#else
    return fopen(FB_TEXT(path)->data, mode);
#endif
}

/* Strict UTF-8, exactly what Python's decoder accepts (no overlongs, no surrogates, max U+10FFFF). */
static int fb_utf8_valid(const unsigned char *s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned char c = s[i];
        size_t k, need;
        uint32_t cp, min;
        if (c < 0x80) { i++; continue; }
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1F; min = 0x80; }
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0F; min = 0x800; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07; min = 0x10000; }
        else return 0;
        for (k = 1; k <= need; k++) {
            if (i + k >= n || (s[i + k] & 0xC0) != 0x80) return 0;
            cp = (cp << 6) | (s[i + k] & 0x3F);
        }
        if (cp < min || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
        i += need + 1;
    }
    return 1;
}

static FbValue fb_read_file(FbValue path, int line) {
    FILE *f = fb_fopen(path, "rb");
    char *buf = NULL;
    size_t len = 0, cap = 0, i, j;
    FbValue t;
    if (!f) {
        if (errno == ENOENT || errno == ENOTDIR) fb_fail_quoted(line, "I couldn't find the file %s.", path);
        fb_fail_quoted(line, "I couldn't read the file %s.", path);
    }
    for (;;) {
        size_t got;
        if (cap - len < 65536) { cap = cap ? cap * 2 : 65536; buf = (char *)fb_xrealloc(buf, cap); }
        got = fread(buf + len, 1, cap - len, f);
        len += got;
        if (got == 0) break;
    }
    if (ferror(f)) {
        fclose(f);
        free(buf);
        fb_fail_quoted(line, "I couldn't read the file %s.", path);
    }
    fclose(f);
    i = (len >= 3 && (unsigned char)buf[0] == 0xEF && (unsigned char)buf[1] == 0xBB && (unsigned char)buf[2] == 0xBF) ? 3 : 0;
    if (!fb_utf8_valid((const unsigned char *)buf + i, len - i)) {
        free(buf);
        fb_fail_quoted(line, "The file %s isn't plain text (UTF-8).", path);
    }
    for (j = 0; i < len; i++) {                     /* drop BOM, turn \r\n into \n */
        if (buf[i] == '\r' && i + 1 < len && buf[i + 1] == '\n') continue;
        buf[j++] = buf[i];
    }
    t = fb_text_n(buf ? buf : "", (int64_t)j);
    free(buf);
    return t;
}

static FbValue fb_read_lines(FbValue path, int line) {
    FbValue text = fb_read_file(path, line);
    FbText *t = FB_TEXT(text);
    FbValue out = fb_list_new(0);
    int64_t start = 0, i;
    for (i = 0; i < t->len; i++) {
        if (t->data[i] == '\n') {
            fb_list_push_owned(&out, fb_text_n(t->data + start, i - start));
            start = i + 1;
        }
    }
    if (start < t->len) fb_list_push_owned(&out, fb_text_n(t->data + start, t->len - start));
    fb_release(text);
    return out;
}

static void fb_write_file(FbValue path, FbValue text, int append, int line) {
    FILE *f = fb_fopen(path, append ? "ab" : "wb");
    FbText *t = FB_TEXT(text);
    int ok;
    if (!f) fb_fail_quoted(line, "I couldn't write to the file %s.", path);
    ok = fwrite(t->data, 1, (size_t)t->len, f) == (size_t)t->len;
    if (fclose(f) != 0) ok = 0;
    if (!ok) fb_fail_quoted(line, "I couldn't write to the file %s.", path);
}

static int fb_file_exists(FbValue path) {
    if (!fb_path_ok(path)) return 0;
#ifdef _WIN32
    {
        wchar_t *p = fb_wide(FB_TEXT(path)->data);
        DWORD a = GetFileAttributesW(p);
        free(p);
        return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
    }
#else
    {
        struct stat st;
        return stat(FB_TEXT(path)->data, &st) == 0 && S_ISREG(st.st_mode);
    }
#endif
}

static FbValue fb_args_list;     /* arguments(): words after the program's name */

static void fb_set_args(int argc, char **argv) {
    int i;
    fb_args_list = fb_list_new(argc > 1 ? argc - 1 : 0);
#if defined(_WIN32) && defined(FB_USE_ARGS)
    {
        int wn = 0;
        LPWSTR *w = CommandLineToArgvW(GetCommandLineW(), &wn);
        if (w) {
            for (i = 1; i < wn; i++) {
                int n = WideCharToMultiByte(CP_UTF8, 0, w[i], -1, NULL, 0, NULL, NULL);
                char *s = (char *)fb_xmalloc((size_t)(n > 0 ? n : 1));
                if (n <= 0 || !WideCharToMultiByte(CP_UTF8, 0, w[i], -1, s, n, NULL, NULL)) s[0] = 0;
                fb_list_push_owned(&fb_args_list, fb_text_n(s, (int64_t)strlen(s)));
                free(s);
            }
            LocalFree(w);
            return;
        }
    }
#endif
    for (i = 1; i < argc; i++) fb_list_push_owned(&fb_args_list, fb_text_clean(argv[i], (int64_t)strlen(argv[i])));
}

static FbValue fb_arguments(void) {
    FbList *src = FB_LIST(fb_args_list);
    FbValue c = fb_list_new(src->len);
    int64_t i;
    for (i = 0; i < src->len; i++) fb_list_push(&c, src->items[i]);
    return c;
}

static FbValue fb_clock_text(int date) {
    const char *fixed = getenv("FAIRBEAR_NOW");      /* "2026-12-19 14:05:09" pins the clock (tests) */
    char s[32];
    if (fixed && strlen(fixed) == 19 && fixed[4] == '-' && fixed[10] == ' ') {
        if (date) return fb_text_n(fixed, 10);
        return fb_text_n(fixed + 11, 8);
    }
    {
        time_t now = time(NULL);
        struct tm *tm = localtime(&now);
        if (!tm) return fb_text_n("", 0);
        strftime(s, sizeof s, date ? "%Y-%m-%d" : "%H:%M:%S", tm);
    }
    return fb_text_n(s, (int64_t)strlen(s));
}

static double fb_now_seconds(void) {
#ifdef _WIN32
    LARGE_INTEGER f, c;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (double)c.QuadPart / (double)f.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + ts.tv_nsec / 1e9;
#endif
}
static double fb_started;
static double fb_timer(void) { return fb_now_seconds() - fb_started; }

static void fb_exit(int64_t code, int line) {
    if (code < 0 || code > 255) fb_fail(line, "exit(...) needs a code from 0 to 255, not %lld.", (long long)code);
    fflush(stdout);
    fflush(stderr);
    exit((int)code);
}

static void fb_init(void) {
    const char *seed = getenv("FAIRBEAR_SEED");
#ifdef _WIN32
    SetConsoleOutputCP(65001);
    SetConsoleCP(65001);
#endif
    fb_started = fb_now_seconds();
    if (seed && *seed) fb_rng_state = (uint64_t)strtoll(seed, NULL, 10);
    else fb_rng_state = (uint64_t)time(NULL) * 1000003u ^ ((uint64_t)fb_getpid() << 16);
}

static void fb_finish(void) {
    fflush(stdout);
    fb_release(fb_caught);
    fb_caught = fb_nothing();
    fb_release(fb_args_list);
    fb_args_list = fb_nothing();
    free(fb_roots);
    fb_roots = NULL;
    if (getenv("FAIRBEAR_LEAKCHECK") && fb_live_objects != 0) {
        fprintf(stderr, "fairbear: %lld objects leaked\n", (long long)fb_live_objects);
        exit(3);
    }
}

/* Run the program on a thread with a big stack, so deep (but finite)
 * recursion reaches the friendly depth limit instead of crashing. */
static void fb_program(void);
#ifdef _WIN32
static DWORD WINAPI fb_thread_main(LPVOID arg) { (void)arg; fb_program(); return 0; }
static void fb_run_program(void) {
    HANDLE h = CreateThread(NULL, (SIZE_T)512 * 1024 * 1024, fb_thread_main, NULL, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
    if (!h) { fb_program(); return; }
    WaitForSingleObject(h, INFINITE);
    CloseHandle(h);
}
#else
static void *fb_thread_main(void *arg) { (void)arg; fb_program(); return NULL; }
static void fb_run_program(void) {
    pthread_t th;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, (size_t)512 * 1024 * 1024);
    if (pthread_create(&th, &attr, fb_thread_main, NULL) != 0) { fb_program(); return; }
    pthread_join(th, NULL);
    pthread_attr_destroy(&attr);
}
#endif

#endif /* FAIRBEAR_RUNTIME_H */
