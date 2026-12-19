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

int main(void) {
Message m = (Message){.tag = MESSAGE_TEXT, .data.text = "hi"};
switch (m.tag) {
case MESSAGE_TEXT: {
Text s = m.data.text;
aurora_print_text(s);
aurora_print_newline();
break;
}
case MESSAGE_NUMBER: {
Number n = m.data.number;
aurora_print_number(n);
aurora_print_newline();
break;
}
case MESSAGE_EMPTY: {
aurora_print_text("empty");
aurora_print_newline();
break;
}
}
m = (Message){.tag = MESSAGE_NUMBER, .data.number = 42};
switch (m.tag) {
case MESSAGE_TEXT: {
Text s = m.data.text;
aurora_print_text(s);
aurora_print_newline();
break;
}
case MESSAGE_NUMBER: {
Number n = m.data.number;
aurora_print_number(n);
aurora_print_newline();
break;
}
case MESSAGE_EMPTY: {
aurora_print_text("empty");
aurora_print_newline();
break;
}
}
m = (Message){.tag = MESSAGE_EMPTY};
switch (m.tag) {
case MESSAGE_TEXT: {
Text s = m.data.text;
aurora_print_text(s);
aurora_print_newline();
break;
}
case MESSAGE_NUMBER: {
Number n = m.data.number;
aurora_print_number(n);
aurora_print_newline();
break;
}
case MESSAGE_EMPTY: {
aurora_print_text("empty");
aurora_print_newline();
break;
}
}
aurora_print_text("Match payload binding test completed");
aurora_print_newline();
}