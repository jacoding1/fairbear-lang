#include "runtime.h"

typedef enum {
    MESSAGE_TEXT = 0,
    MESSAGE_NUMBER = 1,
    MESSAGE_EMPTY = 2,
} Message_Tag;

typedef struct {
    Message_Tag tag;
    union {
        Text text;
        Number number;
    } data;
} Message;

static const char* Message_tag_names[] = {"Text", "Number", "Empty"};

typedef enum {
    HTTPSTATUS_OK = 0,
    HTTPSTATUS_NOTFOUND = 1,
    HTTPSTATUS_ERROR = 2,
} HttpStatus_Tag;

typedef struct {
    HttpStatus_Tag tag;
    union {
        Number ok;
        Text error;
    } data;
} HttpStatus;

static const char* HttpStatus_tag_names[] = {"Ok", "NotFound", "Error"};

int main(void) {
Message msg = {0};
HttpStatus status = {0};
aurora_print_text("Complex enum test completed");
aurora_print_newline();
}