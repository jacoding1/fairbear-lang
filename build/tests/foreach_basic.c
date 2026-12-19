#include "runtime.h"

int main(void) {
AuroraArray numbers = aurora_create_number_array_5(1, 2, 3, 4, 5);
AuroraArray names = aurora_create_text_array_3("Alice", "Bob", "Charlie");
AuroraArray flags = aurora_create_boolean_array_3(true, false, true);
aurora_print_text("Numbers:");
aurora_print_newline();
for (Number __i = 0; __i < aurora_array_length(&numbers); __i++) {
    Number number = aurora_array_get_number(&numbers, __i);
aurora_print_text("  ");
aurora_print_newline();
aurora_print_number(number);
aurora_print_text("");
aurora_print_newline();
}
aurora_print_text("Names:");
aurora_print_newline();
for (Number __i = 0; __i < aurora_array_length(&names); __i++) {
    Text name = aurora_array_get_text(&names, __i);
aurora_print_text("  ");
aurora_print_newline();
aurora_print_text(name);
aurora_print_text("");
aurora_print_newline();
}
aurora_print_text("Flags:");
aurora_print_newline();
for (Number __i = 0; __i < aurora_array_length(&flags); __i++) {
    Boolean flag = aurora_array_get_boolean(&flags, __i);
aurora_print_text("  ");
aurora_print_newline();
aurora_print_boolean(flag);
aurora_print_text("");
aurora_print_newline();
}
AuroraArray empty_numbers = aurora_array_create();
aurora_print_text("Empty array iteration:");
aurora_print_newline();
for (Number __i = 0; __i < aurora_array_length(&empty_numbers); __i++) {
    Number num = aurora_array_get_number(&empty_numbers, __i);
aurora_print_text("This should not print");
aurora_print_newline();
}
aurora_print_text("Done with empty array");
aurora_print_newline();
}