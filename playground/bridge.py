# Runs only in Pyodide. The editor contents are data, never Python source.
import io, os
import asyncio
from js import emit, paint, frameInput, tone, pauseAt, stepping
from fairbear.steps import variables
from fairbear.graphics import KEYS, note_frequency
from pyodide.ffi import to_js

from fairbear.parser import parse
from fairbear.checker import check
from fairbear.interpreter import Interpreter, ProgramExit
from fairbear.diagnostics import (FairbearError, FairbearErrors, FairbearRuntimeError,
                                  format_errors, runtime_message)

os.environ['FAIRBEAR_HEADLESS'] = '1'

class Console:
    left = 65536
    writes = 0
    def write(self, text):
        self.left -= len(text)
        self.writes += 1
        if self.left < 0 or self.writes > 2000:
            raise ValueError('Console limit reached.')
        emit(text)
    def flush(self):
        pass

class Browser(Interpreter):
    async def exec_block(self, body, frame):
        for stmt in body:
            if self.stepping:
                self.stepping = await pauseAt(stmt.line, variables(frame))
            await getattr(self, 's_' + type(stmt).__name__)(stmt, frame)

    def present(self):
        if hasattr(self, 'gfx'):
            s = self.gfx
            paint(s.w, s.h, to_js(s.buf))

    async def builtin(self, e, name, args):
        if name in ('read_file','write_file','read_lines','file_exists','append_to_file'):
            self.fail(e, 'File access is disabled in the playground.')
        result = await super().builtin(e, name, args)
        if name == 'next_frame':
            self.present()
            state = (await frameInput()).to_py()
            self.keys = [key in state['keys'] for key in KEYS]
            self.mouse[:3] = state['mouse']
        elif name == 'wait' and args[0] > 0:
            self.present()
            await asyncio.sleep(min(3600, args[0]))
        elif name in ('beep', 'play_note'):
            tone(note_frequency(args[0]) if name == 'play_note' else args[0], args[1])
        return result

async def main():
    try:
        program = parse(source, 0)
        if program.uses:
            raise ValueError('The playground runs one file. Remove the use line.')
        runner = Browser(check(program), out=Console(), inp=io.StringIO(answers))
        try:
            runner.stepping = stepping
            await runner.run()
        finally:
            runner.present()
        return 'Finished'
    except (FairbearError, FairbearErrors) as exc:
        emit(format_errors(getattr(exc,'errors',[exc]), [('main.farrin',source)])[:65536])
    except FairbearRuntimeError as exc:
        emit(runtime_message(exc.line,exc.message))
    except ValueError as exc:
        emit(str(exc))
    except ProgramExit as exc:
        return 'Exit ' + str(exc.code)
    return 'Error'