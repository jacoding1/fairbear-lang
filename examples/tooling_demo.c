#include "runtime.h"

typedef enum {
    TASKSTATUS_PENDING = 0,
    TASKSTATUS_INPROGRESS = 1,
    TASKSTATUS_COMPLETED = 2,
    TASKSTATUS_FAILED = 3,
} TaskStatus_Tag;

typedef struct {
    TaskStatus_Tag tag;
    union {
    } data;
} TaskStatus;

typedef struct {
    Number id;
    Text name;
    TaskStatus status;
    Number priority;
} Task;

Task create_task(Number task_id, Text task_name) {
Task new_task = {0};
new_task.id = task_id;
new_task.name = task_name;
new_task.status = (TaskStatus){.tag = TASKSTATUS_PENDING};
new_task.priority = 1;
return new_task;
}
Text update_task_status(Task task, TaskStatus new_status) {
task.status = new_status;
aurora_print_text("Task status updated:");
aurora_print_newline();
aurora_print_number(task . name);
aurora_print_newline();
return "Status updated";
}
Text get_status_message(TaskStatus status) {
switch (status.tag) {
case /* Pending */: {
return "⏳ Waiting to start";
break;
}
case /* InProgress */: {
return "🔄 Currently working";
break;
}
case /* Completed */: {
return "✅ Done!";
break;
}
case /* Failed */: {
return "❌ Something went wrong";
break;
}
}
}
int main(void) {
aurora_print_text("=== Aurora Tooling Demo ===");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
create_task task1 = ( 1 , "Implement LSP server" );
create_task task2 = ( 2 , "Build code formatter" );
create_task task3 = ( 3 , "Create CLI tool" );
update_task_status result1 = ( task1 , (TaskStatus){.tag = TASKSTATUS_COMPLETED} );
update_task_status result2 = ( task2 , (TaskStatus){.tag = TASKSTATUS_COMPLETED} );
update_task_status result3 = ( task3 , (TaskStatus){.tag = TASKSTATUS_COMPLETED} );
aurora_print_text("");
aurora_print_newline();
aurora_print_text("=== Task Summary ===");
aurora_print_newline();
list_of_Task tasks = aurora_array_from_elements(3, task1, task2, task3);
for (Number __i = 0; __i < aurora_array_length(&tasks); __i++) {
    Number task = aurora_array_get_number(&tasks, __i);
aurora_print_text("Task: " + task . name);
aurora_print_newline();
aurora_print_text("Status: " + get_status_message(task . status));
aurora_print_newline();
aurora_print_text("Priority: " + task . priority);
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
}
aurora_print_text("🎉 All Aurora tooling features are working!");
aurora_print_newline();
aurora_print_text("");
aurora_print_newline();
aurora_print_text("Available commands:");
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