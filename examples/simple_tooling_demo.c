#include "runtime.h"

typedef enum {
    PRIORITY_LOW = 0,
    PRIORITY_MEDIUM = 1,
    PRIORITY_HIGH = 2,
} Priority_Tag;

typedef struct {
    Priority_Tag tag;
    union {
    } data;
} Priority;

Text get_priority_text(Priority p) {
switch (p.tag) {
case /* Low */: {
return "Low Priority";
break;
}
case /* Medium */: {
return "Medium Priority";
break;
}
case /* High */: {
return "High Priority";
break;
}
}
}
int main(void) {
aurora_print_text("=== Aurora Tooling Demo ===");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Testing enum and pattern matching:");
aurora_print_newline();
Priority task_priority = . High;
aurora_print_text(get_priority_text ( task_priority ));
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Testing arithmetic:");
aurora_print_newline();
Number x = 10;
Number y = 5;
aurora_print_text("x plus y equals:");
aurora_print_newline();
aurora_print_number(x + y);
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
}