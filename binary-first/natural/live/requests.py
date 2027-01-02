"""Previously unseen interactive application requests. Never imported by the generator."""
REQUESTS = {
    "bins": (
        "I need a little stockroom console that stays running. Each input line is one command. "
        "Keep an integer count per item name, initially zero. IN name n adds n, OUT name n "
        "subtracts n only if there is enough stock, and SHOW name just reads. Each replies with "
        "the resulting count for that item. MOVE source target n takes n from the first item "
        "and puts it on the second, replying with both resulting counts in that order separated "
        "by one space. The names in a MOVE are different. Any unsuccessful removal or move "
        "must leave everything untouched and reply with only SHORT. Names are ASCII words, n is a "
        "positive integer, all totals fit in 64 bits. Fields use single spaces. Reply immediately "
        "with one line per command, without prompts. Exit quietly at EOF."),
    "draft": (
        "Make a one-line text editor for a terminal pipe. Start with the empty string. Commands "
        "arrive on separate lines. APPEND followed by one space appends everything after that space "
        "literally, including any extra spaces. CUT n discards the last n bytes, or all if shorter. "
        "Each APPEND and CUT saves the preceding text in undo history, even for a no-op, and clears "
        "redo history. UNDO moves back one edit and REDO reapplies the most recently undone edit. "
        "Ignore an UNDO or REDO that isn't possible. SHOW is read-only. After EVERY command print "
        "the entire current text then LF immediately, even when empty. At EOF, exit without a message. "
        "n is a nonnegative integer. Text contains printable ASCII characters. Up to 5000 commands "
        "and never more than 300 characters in the document."),
    "tickets": (
        "Write a help desk dispatcher on stdin and stdout. Accept one line per command. OPEN id p "
        "adds a waiting ticket and replies with the current number waiting. IDs are unique positive "
        "integers and p is integer priority 0 through 9. CANCEL id removes that ticket if still "
        "waiting. Reply OK if removed and MISSING otherwise. PEEK and NEXT each reply with the id "
        "of the highest priority waiting ticket, choosing the earliest OPEN on ties, or NONE if empty. "
        "NEXT also removes that ticket. PEEK changes nothing. Start empty. One space between words. "
        "At most 2000 commands. Send one reply line immediately per command. No prompts or extra "
        "output on EOF."),
    "meter": (
        "Necesito un medidor interactivo para asignar turnos en un taller. Lee solicitudes, una por "
        "línea, con un segundo entero no negativo y un nombre ASCII sin espacios separados por un "
        "espacio. Los segundos nunca disminuyen. Para cada nombre permite como máximo tres turnos "
        "aceptados en cualquier intervalo de diez segundos. Al llegar una solicitud en el segundo t "
        "cuenta solo las aceptadas del mismo nombre con tiempo estrictamente mayor que t menos 10. "
        "Si ya hay tres, contesta ESPERA y no guardes esta solicitud. En otro caso guarda el turno "
        "y contesta SI. Puede haber varias solicitudes en el mismo segundo. Empieza sin historial. "
        "Hasta 50000 solicitudes. Responde de inmediato con una línea por solicitud sin mensajes "
        "adicionales. Termina al cerrarse la entrada."),
    "canvas": (
        "Build an interactive monochrome pixel editor on an 8 by 8 canvas. All pixels start off. "
        "Commands come on stdin one per line, fields separated by one space. FLIP x y toggles one "
        "pixel. FILL x y w h turns ON all pixels in the rectangle of width w and height h whose "
        "top left is x y. Coordinates start at zero, x increases right and y down. Rectangles are "
        "positive and entirely inside the canvas. CLEAR turns everything off. For each of these "
        "three commands immediately output the total number of on pixels as a decimal line. "
        "For SHOW print the canvas as exactly eight lines of eight characters, top row first, "
        "using # for on and . for off. SHOW makes no changes. No blank separators or prompts. At "
        "EOF exit silently. At most 5000 commands."),
    "median": (
        "Je veux une console qui suit la médiane des mesures. Les commandes arrivent une par ligne. "
        "Au départ la collection est vide. ADD n ajoute une occurrence de l'entier n. DEL n en enlève "
        "une seule si possible, sinon ne change rien. RESET efface toute la collection. GET ne la "
        "modifie pas. Après chaque commande, même GET, affiche immédiatement sur une ligne la médiane "
        "inférieure des nombres encore présents. Pour un effectif pair, prends le plus petit des deux "
        "nombres du milieu après tri. Une collection vide donne EMPTY. Les doublons comptent. Les "
        "nombres sont entre -100 et 100 inclus. Un seul espace entre la commande et n. Au plus 10000 "
        "commandes. Fin de fichier sans affichage supplémentaire."),
    "calendar": (
        "Can you implement a terminal booking calendar for a single room? Start with no reservations. "
        "BOOK id start end tries to reserve a half-open interval [start,end). Reply YES if it was "
        "added, or NO if it overlaps any existing booking. Adjacent bookings are fine. CANCEL id "
        "replies YES and removes an active booking with that id, otherwise NO. FREE start end replies "
        "YES if that interval could be booked now and NO otherwise, without changing anything. COUNT "
        "replies with the number of active bookings. Each BOOK uses a fresh positive integer id. "
        "Times are whole minutes 0 through 1000000 with start less than end. Single spaces separate "
        "fields. Up to 2000 lines. Send the reply for each line immediately followed by LF. No "
        "other output, including at EOF."),
    "lexicon": (
        "I'd like a tiny interactive autocomplete index. Each input line is ADD word, DROP word or "
        "FIND prefix. Words and prefixes are nonempty lowercase ASCII letters, with one separating "
        "space. Start with an empty set. ADD inserts a word if absent. DROP removes it if present. "
        "After ADD or DROP reply with the number of distinct words currently stored. FIND must reply "
        "with the lexicographically smallest stored word beginning with that prefix, or a single "
        "dash if none. The word may equal the prefix. FIND never alters the set. Answer each "
        "command with a single line before reading the next. Exit at EOF. No prompts. Up to 2000 "
        "commands, at most 500 distinct words ever added, at most 30 letters per word or prefix.")
}
