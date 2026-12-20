// Tokenizes Fairbear code with the same engine VS Code uses and checks that
// important words get the right colors (scopes). Run:  npm install && npm test
"use strict";
const fs = require("fs");
const path = require("path");
const vsctm = require("vscode-textmate");
const oniguruma = require("vscode-oniguruma");

const wasm = fs.readFileSync(path.join(require.resolve("vscode-oniguruma"), "..", "onig.wasm")).buffer;
const onigLib = oniguruma.loadWASM(wasm).then(() => ({
  createOnigScanner: (p) => new oniguruma.OnigScanner(p),
  createOnigString: (s) => new oniguruma.OnigString(s),
}));
const registry = new vsctm.Registry({
  onigLib,
  loadGrammar: async () =>
    vsctm.parseRawGrammar(
      fs.readFileSync(path.join(__dirname, "..", "syntaxes", "fairbear.tmLanguage.json"), "utf8"),
      "fairbear.tmLanguage.json"
    ),
});

// [line of code, text to find, scope it must have, (optional) scope it must NOT have]
const CASES = [
  ['let score = 10  # points', "#", "comment.line"],
  ['let score = 10  # points', "let", "storage.type"],
  ['let score = 10  # points', "score", "variable.other.declaration"],
  ['let score = 10  # points', "10", "constant.numeric"],
  ['print "Hi {name}! # not a comment"', "print", "support.function.builtin"],
  ['print "Hi {name}! # not a comment"', "Hi ", "string.quoted.double"],
  ['print "Hi {name}! # not a comment"', "name", "meta.embedded.expression", "string.quoted.double.fairbear meta.embedded.expression.fairbear string"],
  ['print "Hi {name}! # not a comment"', "# not", "string.quoted.double", "comment"],
  ['print "a {{b}} c\\n"', "{{", "constant.character.escape"],
  ['print "a {{b}} c\\n"', "\\n", "constant.character.escape"],
  ["function area(s as Shape) -> Decimal:", "area", "entity.name.function"],
  ["function area(s as Shape) -> Decimal:", "Shape", "entity.name.type"],
  ["function area(s as Shape) -> Decimal:", "Decimal", "support.type.primitive"],
  ["function area(s as Shape) -> Decimal:", "->", "keyword.operator"],
  ["structure Pet:", "Pet", "entity.name.type"],
  ["if age is at least 13 and not done:", "if", "keyword.control"],
  ["if age is at least 13 and not done:", "is at least", "keyword.operator.word"],
  ["if age is at least 13 and not done:", "and", "keyword.operator.word"],
  ["constant MAX = 5", "constant", "storage.type"],
  ["constant MAX = 5", "MAX", "variable.other.declaration"],
  ["let more = 5", "more", "variable.other.declaration", "keyword"],
  ["let a = 1", "a", "variable.other.declaration", "storage"],
  ["let p be a Point = Point(1, 2)", "a", "storage.type"],
  ["repeat 3 times:", "repeat", "keyword.control"],
  ["for each pet at place in pets:", "place", "variable.other.declaration"],
  ...["characters", "piece", "replace", "find", "starts_with", "ends_with"].map(
    name => [`print ${name}(word)`, name, "support.function.builtin"]),
  ["for each pet in pets:", "pets", "", "keyword"],
  ["print decimals(total, 2)", "decimals", "support.function.builtin"],
  ["print area(s)", "area", "entity.name.function.call"],
  ['use "toolbox/quiz"', "use", "keyword.control.import"],
  ['test "a sum":', "test", "keyword.control"],
  ["    expect total is 5", "expect", "keyword.control"],
  ['let pet = Pet(age: 3)', "age", "variable.parameter"],
  ["while true:", "true", "constant.language"],
  ["let x = length of xs", "length of", "support.function.builtin"],
  ["match s:", "match", "keyword.control"],
  ['circle(x, 300, 40, "orange")', "circle", "support.function.builtin"],
  ["next_frame()", "next_frame", "support.function.builtin"],
  ['if ages has "Ann":', "has", "keyword.operator"],
  ["try:", "try", "keyword.control"],
  ['    fail "bad"', "fail", "keyword.control"],
  ["print keys(ages)", "keys", "support.function.builtin"],
  ["    when Circle(r):", "Circle", "entity.name.type"],
];

(async () => {
  const grammar = await registry.loadGrammar("source.fairbear");
  let failed = 0;
  for (const [code, needle, want, notWant] of CASES) {
    const { tokens } = grammar.tokenizeLine(code, vsctm.INITIAL);
    const at = code.indexOf(needle);
    const tok = tokens.find((t) => t.startIndex <= at && at < t.endIndex);
    const scopes = tok ? tok.scopes.join(" ") : "(none)";
    const ok = scopes.includes(want) && !(notWant && scopes.includes(notWant));
    if (!ok) {
      failed++;
      console.log(`FAIL  ${JSON.stringify(code)}  '${needle}'\n      want ${want}${notWant ? " (not " + notWant + ")" : ""}\n      got  ${scopes}`);
    }
  }
  // Every example program must tokenize without hitting an "invalid" scope.
  const examples = path.join(__dirname, "..", "..", "..", "examples");
  for (const f of fs.readdirSync(examples).filter((f) => f.endsWith(".farrin"))) {
    let state = vsctm.INITIAL;
    fs.readFileSync(path.join(examples, f), "utf8").split(/\r?\n/).forEach((line, i) => {
      const r = grammar.tokenizeLine(line, state);
      state = r.ruleStack;
      for (const t of r.tokens) {
        if (t.scopes.some((s) => s.startsWith("invalid"))) {
          failed++;
          console.log(`FAIL  ${f}:${i + 1} invalid token in: ${line}`);
        }
      }
    });
  }
  console.log(failed ? `${failed} grammar check(s) failed` : `All ${CASES.length} grammar checks passed, examples clean.`);
  process.exit(failed ? 1 : 0);
})();
