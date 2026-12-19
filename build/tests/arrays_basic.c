#include "runtime.h"

int main(void) {
AuroraArray numbers = aurora_create_number_array_5(1, 2, 3, 4, 5);
AuroraArray names = aurora_create_text_array_3("Alice", "Bob", "Charlie");
AuroraArray empty_list = aurora_array_create();
aurora_print_text("First number: ");
aurora_print_newline();
aurora_print_number(aurora_array_get_number(&numbers, 0));
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Second name: ");
aurora_print_newline();
aurora_print_text(aurora_array_get_text(&names, 1));
aurora_print_text("");
aurora_print_newline();
aurora_array_set_number(&numbers, 2, 10);
aurora_print_text("Modified third number: ");
aurora_print_newline();
aurora_print_number(aurora_array_get_number(&numbers, 2));
aurora_print_text("");
aurora_print_newline();
Number count = aurora_array_length(&numbers);
aurora_print_text("Array length: ");
aurora_print_newline();
aurora_print_number(count);
aurora_print_text("");
aurora_print_newline();
aurora_array_add_number(&numbers, 6);
aurora_array_add_text(&names, "David");
aurora_print_text("After adding elements:");
aurora_print_newline();
aurora_print_text("Numbers length: ");
aurora_print_newline();
aurora_print_number(aurora_array_length(&numbers));
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Names length: ");
aurora_print_newline();
aurora_print_number(aurora_array_length(&names));
aurora_print_text("");
aurora_print_newline();
}