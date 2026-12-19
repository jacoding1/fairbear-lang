#include "runtime.h"

int main(void) {
Boolean is_ready = true;
Boolean is_finished = false;
aurora_print_text("Is ready: ");
aurora_print_newline();
aurora_print_boolean(is_ready);
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Is finished: ");
aurora_print_newline();
aurora_print_boolean(is_finished);
aurora_print_text("");
aurora_print_newline();
Boolean both_true = true && true;
Boolean one_false = true && false;
Boolean either_true = true || false;
Boolean both_false = false || false;
aurora_print_text("True and True: ");
aurora_print_newline();
aurora_print_boolean(both_true);
aurora_print_text("");
aurora_print_newline();
aurora_print_text("True and False: ");
aurora_print_newline();
aurora_print_boolean(one_false);
aurora_print_text("");
aurora_print_newline();
aurora_print_text("True or False: ");
aurora_print_newline();
aurora_print_boolean(either_true);
aurora_print_text("");
aurora_print_newline();
aurora_print_text("False or False: ");
aurora_print_newline();
aurora_print_boolean(both_false);
aurora_print_text("");
aurora_print_newline();
Boolean not_true = ! true;
Boolean not_false = ! false;
aurora_print_text("Not True: ");
aurora_print_newline();
aurora_print_boolean(not_true);
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Not False: ");
aurora_print_newline();
aurora_print_boolean(not_false);
aurora_print_text("");
aurora_print_newline();
if (is_ready) {
aurora_print_text("Ready to proceed!");
aurora_print_newline();
}
if (! is_finished) {
aurora_print_text("Still working...");
aurora_print_newline();
}
}