/* Acts like a game launcher: starts "launcher.exe game" and exits at once.
 * The "game" stays open for 6 seconds and then writes game-done.txt.
 *   x86_64-w64-mingw32-gcc -O2 -mwindows launcher.c -o launcher.exe */
#include <windows.h>
#include <string.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "game")) {
        Sleep(6000);
        FILE *f = fopen("game-done.txt", "w");
        if (f) { fputs("ok\n", f); fclose(f); }
        return 0;
    }
    char self[MAX_PATH], line[MAX_PATH + 16];
    GetModuleFileNameA(NULL, self, sizeof self);
    snprintf(line, sizeof line, "\"%s\" game", self);
    STARTUPINFOA s = { sizeof s };
    PROCESS_INFORMATION p;
    return CreateProcessA(NULL, line, NULL, NULL, FALSE, 0, NULL, NULL, &s, &p) ? 0 : 1;
}
