"""Performance contracts on emitted C, without timing thresholds in CI."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fairbear.loader import Loader
from fairbear.checker import check
from fairbear.codegen_c import generate_c


def body(name):
    program = check(Loader().load(str(ROOT/'benchmarks'/(name+'.farrin'))))
    return generate_c(program).split('static void fb_program(void) {')[-1].split('\n}')[0]


assert 'fb_text_append(' in body('text'), 'loop still copies every text prefix'
assert 'int64_t v_x ' in body('numbers'), 'numeric local still boxed'
assert 'int64_t v_i ' in body('numbers'), 'range counter still boxed'
assert 'int64_t v_x ' in body('lists'), 'iteration variable still rooted'
assert 'fb_set_owned(' not in body('structures'), 'primitive field write still releases an object'
assert 'fb_dict_position(' in body('dictionaries'), 'read/modify/write still probes twice'
assert 'fb_numbers_new(' in body('lists'), 'append-only numeric list still stores tagged entries'
assert 'fb_numbers_new(' not in generate_c(check(Loader().load(str(ROOT/'tests/run/native_escape.farrin')))).split('static void fb_program(void) {')[-1]
print('PASS: scalar locals, append, packed list eligibility, field stores and dictionary update')
