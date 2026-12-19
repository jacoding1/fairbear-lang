#include "runtime.h"

typedef struct {
    Number width;
    Number height;
} Rectangle;

int main(void) {
Rectangle rect = (Rectangle){.width = 10, .height = 5};
aurora_print_text("Field access and constructor demo completed");
aurora_print_newline();
}