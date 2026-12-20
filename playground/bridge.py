# Runs only in Pyodide. The editor contents are data, never Python source.
import io, os
from js import emit, paint
from pyodide.ffi import to_js
from time import monotonic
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
    last_frame = 0.0

    def present(self):
        if hasattr(self, 'gfx'):
            s = self.gfx
            paint(s.w, s.h, to_js(s.buf))
            self.last_frame = monotonic()

    def gfx_builtin(self, e, name, args):
        result = super().gfx_builtin(e, name, args)
        if name == 'next_frame' and monotonic() - self.last_frame >= max(.05, len(self.gfx.buf)/32000000):
            self.present()
        return result

    def builtin(self, e, name, args):
        if name in ('read_file','write_file','read_lines','file_exists','append_to_file'):
            self.fail(e, 'File access is disabled in the playground.')
        return super().builtin(e,name,args)

def main():
    try:
        program = parse(source, 0)
        if program.uses:
            raise ValueError('The playground runs one file. Remove the use line.')
        runner = Browser(check(program), out=Console(), inp=io.StringIO(answers))
        try:
            runner.run()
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

main()
