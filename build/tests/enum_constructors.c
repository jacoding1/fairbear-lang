#include "runtime.h"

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
Result a = (Result){.tag = RESULT_SUCCESS, .data.success = "ok"};
Result b = (Result){.tag = RESULT_ERROR, .data.error = "E"};
#if FAIRBEAR_ENUM_PRETTY
aurora_print_text(Result_tag_names[a.tag]);
#else
aurora_print_number(a.tag);
#endif
aurora_print_newline();
#if FAIRBEAR_ENUM_PRETTY
aurora_print_text(Result_tag_names[b.tag]);
#else
aurora_print_number(b.tag);
#endif
aurora_print_newline();
aurora_print_text("Constructors test completed");
aurora_print_newline();
}