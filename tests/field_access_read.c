#include "runtime.h"

typedef struct {
    Number x;
    Number y;
} Point;

int main(void) {
Point p = (Point){.x = 10, .y = 20};
aurora_print_number(p . x);
aurora_print_newline();
aurora_print_number(p . y);
aurora_print_newline();
aurora_print_text("Field access read test completed");
aurora_print_newline();
}