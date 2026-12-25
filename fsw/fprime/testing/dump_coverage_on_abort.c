// Writes every instrumented object's coverage counts when SIGABRT ends the process, then lets it end by SIGABRT.
// Preloaded by `just cpp-test` into the measured run's tests, after the sanitizer runtimes. F´'s fatal handler ends a
// failed assert with raise(SIGABRT), before libgcov's exit-time write, so what only a child taking that route runs
// would read as unreached. Preloaded, this object's libgcov master is the one every instrumented extension registers
// with, even loaded RTLD_LOCAL, so one __gcov_dump writes them all. A forked child writes the counts the parent held at
// the fork again, so counts are inflated; gcovr reads taken or not taken, which they do not change. The handler is not
// async-signal-safe, which the tests' SIGABRT, raised from ordinary context, does not need; a dump that deadlocks ends
// the child by its test's deadline, a failure.
// POSIX names sigaction and its flags, which a strict -std= hides without it.
#define _POSIX_C_SOURCE 200809L

#include <gcov.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void dumpThenRaise(int signum) {
    __gcov_dump();
    (void)raise(signum);
}

__attribute__((constructor)) static void install(void) {
    // glibc defines the flags unsigned; sa_flags is the int POSIX declares.
    struct sigaction action = {.sa_flags = (int)(SA_RESETHAND | SA_NODEFER)};
    action.sa_handler = dumpThenRaise;
    if (sigemptyset(&action.sa_mask) != 0 || sigaction(SIGABRT, &action, NULL) != 0) {
        (void)fputs("dump_coverage_on_abort: cannot install its SIGABRT handler\n", stderr);
        _exit(EXIT_FAILURE);
    }
}
