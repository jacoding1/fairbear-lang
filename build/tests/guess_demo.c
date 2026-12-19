#include "runtime.h"

Text check_guess(Number n) {
if (n<5) {
return "Too low!";
}
else if (n>5) {
return "Too high!";
}
else {
return "Correct!";
}
}
int main(void) {
Number guess = 1;
while (guess<8) {
aurora_print_text("Guess: ");
aurora_print_number(guess);
aurora_print_newline();
aurora_print_text(check_guess(guess));
aurora_print_newline();
guess = guess + 2;
}
}