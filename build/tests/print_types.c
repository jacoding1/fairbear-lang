#include "runtime.h"

int main(void) {
Text name = "Jimmy";
Number n = 7;
Decimal d = 3.5;
aurora_print_text("Hello, ");
aurora_print_text(name);
aurora_print_newline();
aurora_print_number(n);
aurora_print_newline();
aurora_print_decimal(d);
aurora_print_newline();
}