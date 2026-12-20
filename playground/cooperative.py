"""Make interpreter dispatch awaitable only in the browser build.

The Python stack must survive frame boundaries even inside a user function
or expression. Transform trusted compiler sources at build time, never user
programs. All other methods (including graphics primitives) stay synchronous.
"""
import ast


class Cooperative(ast.NodeTransformer):
    methods = {'run', 'exec_block', 'loop_body', 'call', 'eval', 'assign',
               'owned', 'place', 'target_value', 'builtin'}

    def visit_Call(self, node):
        self.generic_visit(node)
        fn = node.func
        dispatch = (isinstance(fn, ast.Call) and isinstance(fn.func, ast.Name)
                    and fn.func.id == 'getattr' and isinstance(fn.args[0], ast.Name)
                    and fn.args[0].id == 'self')
        direct = (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                  and fn.value.id == 'self' and fn.attr in self.methods)
        return ast.Await(node) if dispatch or direct else node

    def visit_GeneratorExp(self, node):
        # str.join expects a synchronous iterable, not an async generator.
        self.generic_visit(node)
        if any(isinstance(item, ast.Await) for item in ast.walk(node)):
            return ast.ListComp(node.elt, node.generators)
        return node


def adapt(source):
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Interpreter')
    visitor = Cooperative()
    for i, fn in enumerate(cls.body):
        if not isinstance(fn, ast.FunctionDef):
            continue
        if fn.name in visitor.methods or fn.name.startswith(('s_', 'e_')):
            visitor.visit(fn)
            cls.body[i] = ast.AsyncFunctionDef(**{k: getattr(fn, k) for k in fn._fields})
    result = ast.unparse(ast.fix_missing_locations(tree))
    compile(result, 'browser_interpreter.py', 'exec')
    return result
