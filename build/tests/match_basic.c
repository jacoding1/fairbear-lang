#include "runtime.h"

typedef enum {
    STATUS_SUCCESS = 0,
    STATUS_ERROR = 1,
} Status_Tag;

typedef struct {
    Status_Tag tag;
    union {
    } data;
} Status;

static const char* Status_tag_names[] = {"Success", "Error"};

int main(void) {
Status result = {0};
switch (result.tag) {
case STATUS_SUCCESS: {
aurora_print_text("Operation succeeded");
aurora_print_newline();
break;
}
case STATUS_ERROR: {
aurora_print_text("Operation failed");
aurora_print_newline();
break;
}
}
aurora_print_text("Match test completed");
aurora_print_newline();
}