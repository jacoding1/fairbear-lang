#include "runtime.h"

Number add(Number a, Number b) {
return a + b;
}
int main(void) {
Number x = 0;
while (x<3) {
aurora_print_number(x);
aurora_print_newline();
x = x + 1;
}
Number y = add(2, 3);
done:;
if (y==5) {
aurora_print_text("All good");
aurora_print_newline();
}
else {
goto done;
}
}