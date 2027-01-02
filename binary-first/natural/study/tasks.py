"""Free-form requests. The engine never imports this module. No code examples are sent."""
TASKS = {
    "runs": "Build me a byte run-length reporter. Consume stdin as raw bytes, including any spaces and newlines. "
        "For each maximal run of identical consecutive bytes, print one line containing the unsigned decimal byte "
        "value, one space, then the decimal run length. Empty input produces no lines.",
    "symbols": "I need a report on Linux symbol sizes. My input has no headings. Every row is a name, a tab, "
        "a nonnegative decimal size in bytes, a tab, and an unrelated field. Count how many symbols have size "
        "at least 1024 and sum just those sizes. Output one line with the count, a tab and the sum. "
        "Use zeros if there are none.",
    "requests": "Process access records from our local web server. Each line contains a three-digit HTTP code "
        "from 100 through 599, the nonnegative byte count and a URL, separated by tabs. For every distinct status "
        "that occurs, output the code, number of requests and total bytes, separated by tabs. One line each, "
        "lowest code first, without a header. No lines for an empty input.",
    "window": "I am monitoring a sensor stream. The first integer is a positive window width k, at most 10000, "
        "followed by signed integer readings until EOF. Whitespace separates the numbers. Output the maximum sum "
        "of any k consecutive readings as a single line. If fewer than k readings arrive, print NA and a newline. "
        "Values fit in 64 bits.",
    "ranges": "Can you coalesce our maintenance windows? Each nonempty input line contains two integers start "
        "and end separated by spaces, start less than end. There are no empty lines. The windows are sorted by "
        "start time, and touching windows should merge too. Print each merged pair in order as start, a single "
        "space, end and newline. On an empty file produce no output.",
    "queue": "Simulate a pool of identical workers, initially idle at time 0. Read a worker count from 1 to 32, "
        "then pairs of integers (nonnegative arrival time and positive duration) to EOF, all whitespace separated "
        "and in arrival order. Assign each job to the worker with the earliest free time, breaking ties by lowest "
        "zero-based worker ID, even when several are idle. Its start is the later of arrival and that free time. "
        "For each job write worker ID, start and finish, single spaces between, newline after.",
    "pages": "Estimate page cache performance. Read the capacity C (1 to 64), followed by nonnegative page IDs "
        "below 100000 until EOF, using whitespace separators. Simulate an initially empty least-recently-used "
        "cache of exactly that capacity. Refresh recency on hits, evict only when full, and print total hits and "
        "total misses on one line, in that order, separated by one space.",
    "words": "Give me a concordance of the words on stdin. Split only on ASCII whitespace. Fold ASCII uppercase "
        "to lowercase but leave punctuation alone. For each unique word, print the word, a tab and its count on "
        "one line. Sort the lines by decreasing count then increasing lexical byte order of the word. The input "
        "has at most 500 distinct words. No header.",
    "regions": "Find the connected components of an undirected network. Read n m, then m endpoint pairs "
        "numbered from 0 to n-1, as whitespace separated integers. There are 1 to 100 vertices. Include isolated "
        "vertices and tolerate repeated edges and self-loops. Print the number of components followed by one "
        "space and the size of the largest component, on a single line.",
    "routes": "Make a shortest-path distance table for a directed weighted graph. First read n m, then m triples "
        "u v w, separated by whitespace. Vertices are 0 to n-1, n is 1 to 32 and weights are 0 to 999. Parallel "
        "edges and self-loops are allowed. For source vertex 0, print its minimum distance to each vertex in "
        "vertex order, ONE NUMBER PER LINE. The source has distance 0. Print -1 for unreachable vertices.",
    "build": "Print a deterministic build order. Input consists of integers separated by whitespace. First n m "
        "then m distinct dependency pairs a b meaning task a must finish before b can start. IDs are 0 through "
        "n-1 and 1 <= n <= 100. Always select the smallest ready ID. Print each task on its own line. If there "
        "is any cycle, print only CYCLE with a newline, no partial list.",
    "distance": "Read exactly two ASCII lines, possibly empty, preserving spaces. Write their Levenshtein "
        "distance as one decimal number and a newline. Inserting, removing or replacing one character each costs "
        "one. No transpositions. Ignore the line endings. Each string has at most 256 characters.",
    "life": "Advance Conway's Game of Life by exactly one generation. The first line is the number of rows "
        "and columns separated by one space, each from 1 to 80. Then come that many rows of dots and # signs. "
        "Count the eight neighboring cells, with everything outside dead, no wrapping. A live # survives with "
        "2 or 3 live neighbors. A dead dot becomes live with exactly 3. Output only the new grid, newline per row.",
    "blur": "Create a grayscale image smoothing filter. The first two bytes of stdin are the unsigned width and "
        "height (1 to 100), followed by exactly width times height unsigned grayscale bytes, row major. "
        "Write the same two header bytes. For each pixel in row-major order emit a raw byte equal to the floor "
        "of the mean of the original pixels inside its centered 3 by 3 neighborhood, including itself. At "
        "boundaries count only pixels inside the image. No text, padding or extra newline.",
    "ledger": "Reconcile a ledger of inventory changes. Each line has an item key, a tab and a signed decimal "
        "delta. For each item separately the starting balance is zero. Count the number of times its balance "
        "crossed from nonnegative to negative, and track its final balance. Print one line per item in order of "
        "first occurrence with key, final balance and crossing count separated by tabs. The inputs have no header "
        "and at most 1000 keys, including keys with spaces. Empty input gives empty output.",
    "stack": "Implement a small reverse Polish calculator. Input is a single valid expression of whitespace-"
        "separated tokens to EOF, either signed integers or the operators +, - and *. Each operator pops right "
        "then left and pushes left operator right. All values fit signed 64 bits, stack depth at most 4096. "
        "Print the single final integer followed by newline.",
}
REPHRASED = {
    "runs": "Run-length encode a binary stream for human inspection. Report successive groups of the same "
        "byte as two decimal integers per line separated by a space, byte first and number of repeats second. "
        "Use 0 to 255 for the byte. Even line breaks are data. Nothing in means nothing out.",
    "requests": "Give me a tab-separated status breakdown, with one row per observed HTTP response code in "
        "ascending order. Columns should be code, frequency and sum of sizes. The incoming lines are tab-separated "
        "code (100-599), size (integer >= 0), URL. No headings on either side. Zero records means zero rows.",
    "window": "What's the largest total over a contiguous group of exactly K measurements? Read K first "
        "(1..10000), then all signed measurements. They are integers separated by whitespace. Write a single "
        "decimal result with newline. When there isn't a full group output NA on its own line.",
    "distance": "How many single-character edits does it take to change the first line into the second? "
        "Take the cheapest combination of unit-cost substitutions, deletions and insertions. Print the number "
        "and a line break. Each of the two lines may be empty or hold up to 256 ASCII characters including spaces. "
        "Line terminators aren't part of the strings.",
}
NEGATIVE = {
    "windowed": ("UNSUPPORTED", "Create a desktop app with clickable checkboxes for the days of the week."),
    "files": ("UNSUPPORTED", "Open the named file sales.csv in the current directory, read all its rows and "
              "create a second file by-region.csv alongside it. Do not use standard input or standard output."),
    "forecast": ("UNSUPPORTED", "Download a current hourly weather forecast from a web service and show me "
                 "the warmest hour tomorrow."),
    "convert": ("CLARIFY", "Convert these measurements to the units I normally use."),
    "report": ("CLARIFY", "Please generate the usual report. I haven't decided how the data will be laid out."),
    "score": ("CLARIFY", "I need one score per applicant from my custom formula. I will supply the formula later."),
}
