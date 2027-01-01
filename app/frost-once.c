/* Open an app once: frost-once <app id> <command...>
 * If the app already has a window, bring it to the front. If it is still starting, do nothing. Otherwise start it. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "toplevel-client.h"

struct win { struct zwlr_foreign_toplevel_handle_v1 *h; char *id; bool child, gone; struct win *next; };
static struct win *wins; static struct wl_seat *seat; static struct zwlr_foreign_toplevel_manager_v1 *man;

static void t_title(void *d, struct zwlr_foreign_toplevel_handle_v1 *h, const char *s) { (void)d; (void)h; (void)s; }
static void t_id(void *d, struct zwlr_foreign_toplevel_handle_v1 *h, const char *s) { (void)h; struct win *w = d; free(w->id); w->id = strdup(s); }
static void t_out(void *d, struct zwlr_foreign_toplevel_handle_v1 *h, struct wl_output *o) { (void)d; (void)h; (void)o; }
static void t_state(void *d, struct zwlr_foreign_toplevel_handle_v1 *h, struct wl_array *a) { (void)d; (void)h; (void)a; }
static void t_done(void *d, struct zwlr_foreign_toplevel_handle_v1 *h) { (void)d; (void)h; }
static void t_closed(void *d, struct zwlr_foreign_toplevel_handle_v1 *h) { (void)h; ((struct win *)d)->gone = true; }
static void t_parent(void *d, struct zwlr_foreign_toplevel_handle_v1 *h, struct zwlr_foreign_toplevel_handle_v1 *p) { (void)h; ((struct win *)d)->child = p != NULL; }
static const struct zwlr_foreign_toplevel_handle_v1_listener TL = {t_title, t_id, t_out, t_out, t_state, t_done, t_closed, t_parent};
static void m_new(void *d, struct zwlr_foreign_toplevel_manager_v1 *m, struct zwlr_foreign_toplevel_handle_v1 *h) {
    (void)d; (void)m; struct win *w = calloc(1, sizeof *w); if (!w) return;
    w->h = h; w->next = wins; wins = w; zwlr_foreign_toplevel_handle_v1_add_listener(h, &TL, w);
}
static void m_end(void *d, struct zwlr_foreign_toplevel_manager_v1 *m) { (void)d; (void)m; }
static const struct zwlr_foreign_toplevel_manager_v1_listener ML = {m_new, m_end};
static void r_add(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) {
    (void)d;
    if (!strcmp(i, wl_seat_interface.name) && !seat) seat = wl_registry_bind(r, n, &wl_seat_interface, 1);
    else if (!strcmp(i, zwlr_foreign_toplevel_manager_v1_interface.name)) { man = wl_registry_bind(r, n, &zwlr_foreign_toplevel_manager_v1_interface, v < 3 ? v : 3); zwlr_foreign_toplevel_manager_v1_add_listener(man, &ML, NULL); }
}
static void r_del(void *d, struct wl_registry *r, uint32_t n) { (void)d; (void)r; (void)n; }
static const struct wl_registry_listener RL = {r_add, r_del};

static bool forward(const char *id) {
    struct wl_display *dp = wl_display_connect(NULL); bool found = false; if (!dp) return false;
    wl_registry_add_listener(wl_display_get_registry(dp), &RL, NULL);
    for (int i = 0; i < 3; i++) if (wl_display_roundtrip(dp) < 0) return false;
    if (man && seat) for (int child = 0; child < 2; child++) /* main windows first, so an open question of the app ends up on top */
        for (struct win *w = wins; w; w = w->next) if (!w->gone && w->id && !strcmp(w->id, id) && w->child == (child == 1)) {
            zwlr_foreign_toplevel_handle_v1_unset_minimized(w->h); zwlr_foreign_toplevel_handle_v1_activate(w->h, seat); found = true; }
    wl_display_roundtrip(dp); wl_display_disconnect(dp); return found;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <app id> <command...>\n", argv[0]); return 2; }
    if (forward(argv[1])) return 0;
    const char *dir = getenv("XDG_RUNTIME_DIR"); char p[512];
    if (dir && !strchr(argv[1], '/')) {
        /* the started app keeps this file locked for as long as it runs */
        snprintf(p, sizeof p, "%s/frost-once-%s", dir, argv[1]); int f = open(p, O_RDWR | O_CREAT, 0600); struct stat s;
        if (f >= 0 && flock(f, LOCK_EX | LOCK_NB) == 0) futimens(f, NULL);
        else if (f >= 0 && fstat(f, &s) == 0) { if (time(NULL) - s.st_mtime < 20) return 0; close(f); } /* no window after 20 s: it is stuck, so start another */
    }
    execvp(argv[2], argv + 2); perror(argv[2]); return 127;
}
