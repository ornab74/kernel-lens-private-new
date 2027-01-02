"""A constrained vocabulary for arithmetic, data movement, control and I/O."""

def grammar():
    return r'''root ::= "PROGRAM\n" line+ "END" "\n"? | "UNSUPPORTED" | "CLARIFY"
line ::= [ ]{0,20} (assignment | "if " condition " {" | "while " condition " {" | "} else {" | "}" | "break" | "continue" | "stop" | "invalid" | ("print(" | "emit(" | "put(") expr ")" | "nl()") "\n"
condition ::= expr (" " ("==" | "!=" | "<" | ">" | "<=" | ">=") " " expr)?
name ::= [a-zA-Z_][a-zA-Z_0-9]{0,30}
number ::= [0-9]{1,19}
text ::= "\"" ([^"\\\n\r] | "\\" ["\\/bfnrt])* "\""
expr ::= atom (" " [-+*/%&|^] " " atom)*
atom ::= "-"? (name ("[" expr "]")? | number | text | call | "(" expr ")")
sep ::= "," " "?
assignment ::= name ("[" expr "]")? " = " expr
call ::= ("token()" | "line()" | "size()") | ("int(" | "isint(" | "str(" | "byte(" | "len(" | "lower(" | "trim(") expr ")" | ("min(" | "max(" | "fields(" | "char(" | "cmp(" | "cat(") expr sep expr ")" | ("part(" | "find(" | "slice(") expr sep expr sep expr ")"
'''
