#ifndef FAIRBEAR_RUNTIME_H
#define FAIRBEAR_RUNTIME_H

#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

typedef int64_t Number;
typedef double Decimal;
typedef const char* Text;
typedef bool Boolean;

// Dynamic array structure
typedef struct {
    void** data;
    size_t size;
    size_t capacity;
} AuroraArray;

static inline void aurora_print_text(Text t) { printf("%s", t); }
static inline void aurora_print_number(Number n) { printf("%lld", (long long)n); }
static inline void aurora_print_decimal(Decimal d) { printf("%g", d); }
static inline void aurora_print_boolean(Boolean b) { printf("%s", b ? "true" : "false"); }
static inline void aurora_print_newline(void) { printf("\n"); }

static inline char* aurora_concat_text(Text a, Text b) {
    size_t la = strlen(a), lb = strlen(b);
    char* out = (char*)malloc(la + lb + 1);
    if(!out) { fprintf(stderr, "Out of memory\n"); exit(1); }
    memcpy(out, a, la);
    memcpy(out + la, b, lb);
    out[la+lb] = 0;
    return out;
}

// Array functions
static inline AuroraArray aurora_array_create(void) {
    AuroraArray arr = {0};
    arr.capacity = 4;
    arr.data = (void**)malloc(arr.capacity * sizeof(void*));
    if (!arr.data) { fprintf(stderr, "Out of memory\n"); exit(1); }
    return arr;
}

static inline void aurora_array_add_number(AuroraArray* arr, Number value) {
    if (arr->size >= arr->capacity) {
        arr->capacity *= 2;
        arr->data = (void**)realloc(arr->data, arr->capacity * sizeof(void*));
        if (!arr->data) { fprintf(stderr, "Out of memory\n"); exit(1); }
    }
    arr->data[arr->size++] = (void*)(intptr_t)value;
}

static inline void aurora_array_add_text(AuroraArray* arr, Text value) {
    if (arr->size >= arr->capacity) {
        arr->capacity *= 2;
        arr->data = (void**)realloc(arr->data, arr->capacity * sizeof(void*));
        if (!arr->data) { fprintf(stderr, "Out of memory\n"); exit(1); }
    }
    arr->data[arr->size++] = (void*)value;
}

static inline void aurora_array_add_boolean(AuroraArray* arr, Boolean value) {
    if (arr->size >= arr->capacity) {
        arr->capacity *= 2;
        arr->data = (void**)realloc(arr->data, arr->capacity * sizeof(void*));
        if (!arr->data) { fprintf(stderr, "Out of memory\n"); exit(1); }
    }
    arr->data[arr->size++] = (void*)(intptr_t)value;
}

static inline void aurora_array_add_decimal(AuroraArray* arr, Decimal value) {
    if (arr->size >= arr->capacity) {
        arr->capacity *= 2;
        arr->data = (void**)realloc(arr->data, arr->capacity * sizeof(void*));
        if (!arr->data) { fprintf(stderr, "Out of memory\n"); exit(1); }
    }
    // Store decimal as a pointer to allocated memory
    Decimal* ptr = (Decimal*)malloc(sizeof(Decimal));
    if (!ptr) { fprintf(stderr, "Out of memory\n"); exit(1); }
    *ptr = value;
    arr->data[arr->size++] = (void*)ptr;
}

// Simple array creation functions using individual calls
static inline AuroraArray aurora_create_number_array_1(Number v1) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_number(&arr, v1);
    return arr;
}

static inline AuroraArray aurora_create_number_array_2(Number v1, Number v2) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_number(&arr, v1);
    aurora_array_add_number(&arr, v2);
    return arr;
}

static inline AuroraArray aurora_create_number_array_3(Number v1, Number v2, Number v3) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_number(&arr, v1);
    aurora_array_add_number(&arr, v2);
    aurora_array_add_number(&arr, v3);
    return arr;
}

static inline AuroraArray aurora_create_number_array_4(Number v1, Number v2, Number v3, Number v4) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_number(&arr, v1);
    aurora_array_add_number(&arr, v2);
    aurora_array_add_number(&arr, v3);
    aurora_array_add_number(&arr, v4);
    return arr;
}

static inline AuroraArray aurora_create_number_array_5(Number v1, Number v2, Number v3, Number v4, Number v5) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_number(&arr, v1);
    aurora_array_add_number(&arr, v2);
    aurora_array_add_number(&arr, v3);
    aurora_array_add_number(&arr, v4);
    aurora_array_add_number(&arr, v5);
    return arr;
}

static inline AuroraArray aurora_create_text_array_1(Text v1) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_text(&arr, v1);
    return arr;
}

static inline AuroraArray aurora_create_text_array_2(Text v1, Text v2) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_text(&arr, v1);
    aurora_array_add_text(&arr, v2);
    return arr;
}

static inline AuroraArray aurora_create_text_array_3(Text v1, Text v2, Text v3) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_text(&arr, v1);
    aurora_array_add_text(&arr, v2);
    aurora_array_add_text(&arr, v3);
    return arr;
}

static inline AuroraArray aurora_create_boolean_array_1(Boolean v1) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_boolean(&arr, v1);
    return arr;
}

static inline AuroraArray aurora_create_boolean_array_2(Boolean v1, Boolean v2) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_boolean(&arr, v1);
    aurora_array_add_boolean(&arr, v2);
    return arr;
}

static inline AuroraArray aurora_create_boolean_array_3(Boolean v1, Boolean v2, Boolean v3) {
    AuroraArray arr = aurora_array_create();
    aurora_array_add_boolean(&arr, v1);
    aurora_array_add_boolean(&arr, v2);
    aurora_array_add_boolean(&arr, v3);
    return arr;
}

// Generic fallback for backward compatibility
static inline AuroraArray aurora_array_from_elements(int count, ...) {
    AuroraArray arr = aurora_array_create();
    va_list args;
    va_start(args, count);
    
    for (int i = 0; i < count; i++) {
        intptr_t value = va_arg(args, intptr_t);
        arr.data[arr.size++] = (void*)value;
    }
    
    va_end(args);
    return arr;
}

static inline Number aurora_array_get_number(AuroraArray* arr, Number index) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    return (Number)(intptr_t)arr->data[index];
}

static inline Text aurora_array_get_text(AuroraArray* arr, Number index) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    return (Text)arr->data[index];
}

static inline Boolean aurora_array_get_boolean(AuroraArray* arr, Number index) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    return (Boolean)(intptr_t)arr->data[index];
}

static inline Decimal aurora_array_get_decimal(AuroraArray* arr, Number index) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    return *(Decimal*)arr->data[index];
}

static inline void aurora_array_set_number(AuroraArray* arr, Number index, Number value) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    arr->data[index] = (void*)(intptr_t)value;
}

static inline void aurora_array_set_text(AuroraArray* arr, Number index, Text value) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    arr->data[index] = (void*)value;
}

static inline void aurora_array_set_boolean(AuroraArray* arr, Number index, Boolean value) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    arr->data[index] = (void*)(intptr_t)value;
}

static inline void aurora_array_set_decimal(AuroraArray* arr, Number index, Decimal value) {
    if (index < 0 || (size_t)index >= arr->size) {
        fprintf(stderr, "Array index out of bounds: %lld\n", (long long)index);
        exit(1);
    }
    // Free existing decimal if it exists, then allocate new one
    if (arr->data[index]) {
        free(arr->data[index]);
    }
    Decimal* ptr = (Decimal*)malloc(sizeof(Decimal));
    if (!ptr) { fprintf(stderr, "Out of memory\n"); exit(1); }
    *ptr = value;
    arr->data[index] = (void*)ptr;
}

static inline Number aurora_array_length(AuroraArray* arr) {
    return (Number)arr->size;
}

static inline void aurora_array_free(AuroraArray* arr) {
    if (arr->data) {
        free(arr->data);
        arr->data = NULL;
        arr->size = 0;
        arr->capacity = 0;
    }
}

#endif
