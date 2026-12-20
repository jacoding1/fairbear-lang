/* Hand-written baselines for the bounded inputs in run.py. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>

typedef struct { int64_t x, y; } Point;
typedef struct { int64_t key, value; int used; } Entry;
static Entry table[8192];
static Entry *slot(int64_t key) {
    uint32_t i = ((uint32_t)key * 2654435761u) >> 19;
    while (table[i].used && table[i].key != key) i = (i + 1) & 8191;
    return &table[i];
}

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    int64_t n = strtoll(argv[2], NULL, 10), total = 0;
    if (n < 1 || n > 50000000) return 1;
    if (!strcmp(argv[1], "numbers")) {
        total = 42;
        for (int64_t i = 1; i <= n; i++) total = (total * 31 + i) % 1000003;
    } else if (!strcmp(argv[1], "lists")) {
        int64_t *xs = NULL, cap = 0;
        for (int64_t i = 1; i <= n; i++) {
            if (i > cap) {
                cap = cap ? cap * 2 : 4;
                xs = realloc(xs, sizeof(*xs) * cap);
                if (!xs) return 2;
            }
            xs[i-1] = i;
        }
        for (int64_t i = 0; i < n; i++) total += xs[i];
        free(xs);
    } else if (!strcmp(argv[1], "structures")) {
        Point p = {1, 2};
        for (int64_t i = 1; i <= n; i++) {
            p.x += i;
            p.y += p.x % 97;
        }
        printf("%" PRId64 " %" PRId64 "\n", p.x, p.y);
        return 0;
    } else if (!strcmp(argv[1], "dictionaries")) {
        for (int64_t i = 0; i < 4096; i++) *slot(i) = (Entry){i, 0, 1};
        for (int64_t i = 1; i <= n; i++) slot(i % 4096)->value += i;
        for (int64_t i = 0; i < 4096; i++) total += slot(i)->value % 997;
    } else if (!strcmp(argv[1], "text")) {
        char *s = NULL;
        size_t cap = 0, len = 0;
        for (int64_t i = 0; i < n; i++) {
            if (len + 8 > cap) {
                cap = cap ? cap * 2 : 8;
                s = realloc(s, cap);
                if (!s) return 2;
            }
            memcpy(s + len, "Fairbear", 8);
            len += 8;
        }
        for (size_t i = 0; i < len; i++) if (s[i] != 'a') total++;
        free(s);
    } else return 1;
    printf("%" PRId64 "\n", total);
    return 0;
}
