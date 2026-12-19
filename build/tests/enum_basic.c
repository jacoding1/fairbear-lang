#include "runtime.h"

typedef enum {
    COLOR_RED = 0,
    COLOR_GREEN = 1,
    COLOR_BLUE = 2,
} Color_Tag;

typedef struct {
    Color_Tag tag;
    union {
    } data;
} Color;

static const char* Color_tag_names[] = {"Red", "Green", "Blue"};

typedef enum {
    RESULT_SUCCESS = 0,
    RESULT_ERROR = 1,
} Result_Tag;

typedef struct {
    Result_Tag tag;
    union {
        Text success;
        Text error;
    } data;
} Result;

static const char* Result_tag_names[] = {"Success", "Error"};

int main(void) {
Result status = {0};
aurora_print_text("Enum test completed");
aurora_print_newline();
}