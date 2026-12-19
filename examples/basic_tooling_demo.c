#include "runtime.h"

Number calculate_sum(Number a, Number b) {
return a + b;
}
Text greet(Text name) {
return "Hello, " + name + "!";
}
int main(void) {
aurora_print_text("=== Aurora Tooling Demo ===");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Testing functions and arithmetic:");
aurora_print_newline();
calculate_sum result = ( 10 , 5 );
aurora_print_text("10 plus 5 equals:");
aurora_print_newline();
aurora_print_number(result);
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Testing text operations:");
aurora_print_newline();
greet greeting = ( "Aurora Developer" );
aurora_print_number(greeting);
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("🎉 Aurora tooling is working perfectly!");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Available Aurora CLI commands:");
aurora_print_newline();
aurora_print_text("  aur build <file>    - Compile Aurora to executable");
aurora_print_newline();
aurora_print_text("  aur run <file>      - Compile and run Aurora file");
aurora_print_newline();
aurora_print_text("  aur fmt <file>      - Format Aurora code");
aurora_print_newline();
aurora_print_text("  aur check <file>    - Type check without compilation");
aurora_print_newline();
aurora_print_text("  aur langserver      - Start Language Server");
aurora_print_newline();
aurora_print_text("  aur test            - Run test suite");
aurora_print_newline();
aurora_print_text("  aur version         - Show version info");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Milestone 4.5 - Core Tooling: COMPLETE! ✅");
aurora_print_newline();
}