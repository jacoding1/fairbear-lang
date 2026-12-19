#include "runtime.h"

typedef struct {
    Number x;
    Number y;
} Point;

int main(void) {
Point p = (Point){.x = 5, .y = 10};
aurora_print_text("Initial point:");
aurora_print_newline();
aurora_print_number(p . x);
aurora_print_newline();
aurora_print_number(p . y);
aurora_print_newline();
p.x = 15;
p.y = 25;
aurora_print_text("After field assignment:");
aurora_print_newline();
aurora_print_number(p . x);
aurora_print_newline();
aurora_print_number(p . y);
aurora_print_newline();
aurora_print_text("Simple field assignment test completed");
aurora_print_newline();
}