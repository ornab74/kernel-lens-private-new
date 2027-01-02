"""Only these two transcripts per request can be used by the selector or sent back in feedback."""
from .protocol import transcript

EXAMPLES = {
    "bins": [
        [("SHOW pins","0"),("IN pins 8","8"),("OUT pins 2","6"),("MOVE pins drawer 4","2 4"),
         ("SHOW drawer","4")],
        [("IN a 3","3"),("MOVE a b 4","SHORT"),("OUT b 1","SHORT"),("SHOW a","3"),("SHOW b","0")]],
    "draft": [
        [("APPEND one","one"),("APPEND  two","one two"),("CUT 3","one "),("UNDO","one two"),
         ("REDO","one "),("SHOW","one ")],
        [("UNDO",""),("APPEND hi","hi"),("CUT 9",""),("UNDO","hi"),("APPEND !","hi!"),("REDO","hi!")]],
    "tickets": [
        [("OPEN 30 3","1"),("OPEN 11 4","2"),("OPEN 4 4","3"),("PEEK","11"),("NEXT","11"),("NEXT","4")],
        [("NEXT","NONE"),("OPEN 3 0","1"),("CANCEL 3","OK"),("CANCEL 3","MISSING"),("PEEK","NONE")]],
    "meter": [
        [("1 ana","SI"),("1 ana","SI"),("5 ana","SI"),("10 ana","ESPERA"),("11 ana","SI")],
        [("0 b","SI"),("0 b","SI"),("0 b","SI"),("0 b","ESPERA"),("0 a","SI"),("10 b","SI")]],
    "canvas": [
        [("FLIP 1 0","1"),("FLIP 0 1","2"),("SHOW",".#......\n#......."+6*"\n........"),
         ("FLIP 1 0","1"),("CLEAR","0")],
        [("FILL 0 0 2 2","4"),("FILL 1 1 2 2","7"),("FLIP 2 2","6"),("CLEAR","0")]],
    "median": [
        [("GET","EMPTY"),("ADD 5","5"),("ADD -2","-2"),("ADD 10","5"),("DEL 5","-2")],
        [("ADD 0","0"),("ADD 0","0"),("DEL 0","0"),("DEL 1","0"),("RESET","EMPTY"),("GET","EMPTY")]],
    "calendar": [
        [("BOOK 1 5 10","YES"),("FREE 9 12","NO"),("BOOK 2 10 12","YES"),("COUNT","2"),
         ("CANCEL 1","YES"),("FREE 9 10","YES")],
        [("BOOK 7 0 30","YES"),("BOOK 8 4 11","NO"),("COUNT","1"),("CANCEL 8","NO"),("CANCEL 7","YES")]],
    "lexicon": [
        [("ADD lime","1"),("ADD lemon","2"),("FIND l","lemon"),("FIND li","lime"),("FIND a","-")],
        [("ADD a","1"),("ADD a","1"),("ADD ab","2"),("FIND a","a"),("DROP a","1"),("FIND a","ab")]],
}


def visible(name):
    return list(map(transcript,EXAMPLES[name]))
