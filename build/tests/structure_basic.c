#include "runtime.h"

typedef struct {
    Text name;
    Number age;
} Person;

int main(void) {
Person john = {0};
aurora_print_text("Structure test completed");
aurora_print_newline();
}