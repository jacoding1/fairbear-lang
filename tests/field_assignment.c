#include "runtime.h"

typedef struct {
    Number x;
    Number y;
} Point;

typedef struct {
    Number width;
    Number height;
    Point center;
} Rectangle;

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
Rectangle rect = (Rectangle){.width = 100, .height = 50, .center = (Point){.x = 0, .y = 0}};
aurora_print_text("Initial rectangle center:");
aurora_print_newline();
aurora_print_number(rect . center . x);
aurora_print_newline();
aurora_print_number(rect . center . y);
aurora_print_newline();
rect.width = 200;
rect.height = 75;
rect.center = (Point){.x = 10, .y = 20};
aurora_print_text("After field assignment:");
aurora_print_newline();
aurora_print_number(rect . width);
aurora_print_newline();
aurora_print_number(rect . height);
aurora_print_newline();
aurora_print_number(rect . center . x);
aurora_print_newline();
aurora_print_number(rect . center . y);
aurora_print_newline();
aurora_print_text("Field assignment test completed");
aurora_print_newline();
}