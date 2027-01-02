"""An additional panel of practical jobs. Only the request strings cross the model boundary."""
REQUESTS = {
    "grayturn": ("English",
        "Write a Linux filter I can pipe a binary PPM photo into. Rotate it 90 degrees clockwise and return a "
        "binary grayscale PGM. The input header is exactly P6, LF, width in decimal, one space, height, LF, "
        "255, LF. No padding or comments. Dimensions are 1..1024. What follows is width times height RGB triples "
        "in row-major order, one byte per channel, including possible whitespace bytes. The gray byte must "
        "be floor((77*R + 150*G + 29*B + 128)/256). Use P5 in the output header, the new width and height and "
        "the same formatting. Write the raster in its new row order with nothing after it."),
    "routesum": ("Español",
        "Necesito un informe de tráfico para mi servidor. Cada línea de la entrada estándar contiene código HTTP "
        "(100 a 599), cantidad de bytes (entero no negativo) y URL, separados por tabuladores, sin cabecera. "
        "Agrupa por la ruta que queda al quitar el primer signo de interrogación y todo lo que le sigue. Las "
        "rutas son ASCII no vacías y hay como máximo 1000 distintas. Suma los bytes y cuenta tanto las solicitudes "
        "como los errores (código mayor o igual a 400) de cada ruta. Muestra solo las diez rutas con más bytes "
        "totales o todas si hay menos. En los empates usa el orden lexicográfico ascendente de la ruta. Imprime "
        "ruta, solicitudes, errores y bytes totales, separados por tabuladores, con salto de línea tras cada fila. "
        "Sin cabecera ni salida para un archivo vacío."),
    "footprint": ("Français",
        "Écris un outil pour agréger la taille des symboles d'un noyau Linux. Chaque ligne sur l'entrée standard "
        "contient quatre champs séparés par des tabulations, sans en-tête. Dans l'ordre, un nom de symbole, sa "
        "taille en octets (entier positif ou nul), un champ à ignorer et un chemin de fichier relatif. Ignore les "
        "chemins sans / ou commençant par /. Pour les autres, groupe par le premier composant du chemin avant "
        "le premier /. Compte les fichiers distincts (chemins complets) et les symboles (toutes les lignes du "
        "groupe) puis additionne les tailles même si des noms se répètent. Une ligne par groupe dans l'ordre "
        "lexicographique des octets, avec le composant, le nombre de fichiers, le nombre de symboles et la taille "
        "totale, séparés par des tabulations, puis un saut de ligne. Pas d'en-tête. Au plus 100 groupes, 100000 "
        "lignes, chemins ASCII. Une entrée vide ne donne aucune sortie."),
    "bootgap": ("中文",
        "请写一个 Linux 启动日志分析程序。从标准输入逐行读取日志，只接受行首为左方括号、零个或多个普通空格、"
        "一到九个十进制数字表示的秒数、一个小数点、恰好六个十进制数字表示的微秒数、右方括号的行。"
        "右方括号后可有任意内容。忽略其他行。按原顺序比较相邻两条有效记录的时间戳，找出最大的非负时间差，"
        "单位为微秒。时间倒退时跳过该次比较，但仍把新记录作为下次比较的起点。相同最大值取最早的一对。"
        "输出一行，依次为有效记录总数、最大差值、该对中后一条记录在原文件中的行号（从1开始，包含无效行），"
        "以制表符分隔，最后换行。如果没有可用的非负差值，只输出 NA 并换行。"),
    "csvjson": ("English",
        "Turn CSV on stdin into JSON Lines with one compact JSON array of strings per physical input line. "
        "All records are well formed and use printable ASCII bytes, a comma between fields and LF or CRLF "
        "between records. There is no header. Unquoted fields contain neither comma nor quote. A quoted field "
        "can contain commas and double quotes. Inside it a pair of double quotes means one literal quote. No "
        "multiline fields or padding outside quotes. Preserve spaces, empty fields and trailing empty fields. "
        "An empty line means one empty field. In JSON escape only backslash and double quote with a preceding "
        "backslash. No spaces outside strings. End each array with LF. Empty file means no output."),
    "transact": ("English",
        "I want a little transactional integer database for command logs piped to stdin. One command per line, "
        "single spaces between words. SET key n assigns a signed integer. DEL key removes it if present. GET key "
        "prints its value or NULL if absent. COUNT prints the number of present keys. BEGIN opens a transaction, "
        "ROLLBACK restores all state at the last unmatched BEGIN, and COMMIT keeps the changes while closing "
        "that transaction. A later rollback of an enclosing transaction must also undo inner commits. Changes "
        "are immediately visible. Start empty. Commands are valid with balanced nesting up to 32 and at most "
        "200000 commands. Keys are ASCII words without whitespace. Every GET or COUNT produces exactly one "
        "line ending in LF, nothing else prints."),
    "linediff": ("Deutsch",
        "Ich brauche einen zeilenweisen Vergleich zweier Texte mit möglichst wenigen Einfügungen und Löschungen. "
        "Die erste Eingabezeile enthält n und m durch ein Leerzeichen getrennt, jeweils 0 bis 500. Dann folgen "
        "genau n Zeilen des ersten und m Zeilen des zweiten Textes. Leerzeilen und Leerzeichen im Text sind "
        "wichtig. Wenn die aktuellen Zeilen gleich sind, gib die Zeile mit vorangestelltem = aus und rücke in "
        "beiden Texten vor. Andernfalls wähle eine Löschung aus dem ersten Text (Präfix -) oder eine Einfügung "
        "aus dem zweiten (Präfix +), sodass die Gesamtzahl der Änderungen minimal ist. Bei Gleichstand immer "
        "zuerst löschen. Gib auch den Rest aus, wenn ein Text zu Ende ist. Direkt nach dem Präfix kommt der "
        "Zeileninhalt, danach ein LF. Keine Kopfzeile, keine zusätzlichen Leerzeichen."),
    "subtitles": ("English",
        "I need to retime a subtitle stream. First comes a line with a signed offset in milliseconds. The rest "
        "is zero or more SRT cues, each consisting of a numeric ID line, then exactly HH:MM:SS,mmm --> "
        "HH:MM:SS,mmm on the next line, then one or more nonempty text lines, then a blank line. Add the "
        "offset to both times. Drop cues ending at or before zero, clamp negative starts to zero and renumber "
        "the retained cues in input order starting at 1. Preserve text and the exact timestamp layout including "
        "zero padding. Output each retained cue as ID, timestamps, original text lines and one blank line, all "
        "with LF endings. No other output. End times exceed start times and all nonnegative adjusted times "
        "fit two hour digits."),
}
