#include "runtime.h"

Number fib(Number n) {
if (n<2) {
return n;
}
else {
return fib(n - 1) + fib(n - 2);
}
}
int main(void) {
aurora_print_number(fib(10));
aurora_print_newline();
}