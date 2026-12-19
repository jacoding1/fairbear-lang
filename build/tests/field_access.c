#include "runtime.h"

typedef struct {
    Number x;
    Number y;
} Point;

int main(void) {
Point origin = (Point){.x = 0, .y = 0};
Point p = (Point){.x = 10, .y = 20};
origin = (Point){.x = 5, .y = 5};
aurora_print_text("Field access and constructor test completed");
aurora_print_newline();
}