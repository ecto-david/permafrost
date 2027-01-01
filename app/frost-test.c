/* Permafrost Timing Test: touch pads with sound, and live timing numbers. */
#define _GNU_SOURCE
#include <SDL3/SDL.h>
#include <SDL3_ttf/SDL_ttf.h>
#include <alsa/asoundlib.h>
#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define COLS 8
#define ROWS 4
#define PADS (COLS * ROWS)
#define NS 1000000000LL

static long long now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * NS + t.tv_nsec; }
static bool go_realtime(int prio) { struct sched_param p = {.sched_priority = prio}; return pthread_setschedparam(pthread_self(), SCHED_FIFO, &p) == 0; }

/* ---------- timing: wake every 1 ms, record how late ---------- */
static _Atomic long long sec_worst, all_worst, late_sum, late_n, over_ms;
static _Atomic bool timing_rt;
static void *timing_thread(void *a) {
    (void)a; timing_rt = go_realtime(80);
    sleep(5); /* let startup settle */
    long long next = now_ns();
    for (;;) {
        next += 1000000;
        struct timespec t = {next / NS, next % NS};
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
        long long late = now_ns() - next;
        if (late > 500000000LL) { next = now_ns(); continue; } /* long stall such as sleep: start again */
        if (late > sec_worst) sec_worst = late;
        if (late > all_worst) all_worst = late;
        if (late > 1000000) over_ms++;
        late_sum += late; late_n++;
    }
    return NULL;
}

/* ---------- sound: one soft tone per pad ---------- */
static _Atomic int held[PADS], strike[PADS];
static _Atomic int xruns, buf_frames; static _Atomic bool sound_ok;
static char sound_msg[96] = "starting";
static snd_pcm_t *open_pcm(const char *dev, snd_pcm_uframes_t *period) {
    snd_pcm_t *p; snd_pcm_hw_params_t *h; unsigned rate = 48000; int e;
    if ((e = snd_pcm_open(&p, dev, SND_PCM_STREAM_PLAYBACK, 0)) < 0) goto fail;
    snd_pcm_hw_params_alloca(&h); snd_pcm_hw_params_any(p, h);
    snd_pcm_uframes_t buf; *period = 128;
    if ((e = snd_pcm_hw_params_set_access(p, h, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0 ||
        (e = snd_pcm_hw_params_set_format(p, h, SND_PCM_FORMAT_S16_LE)) < 0 ||
        (e = snd_pcm_hw_params_set_channels(p, h, 2)) < 0 ||
        (e = snd_pcm_hw_params_set_rate_near(p, h, &rate, 0)) < 0 ||
        (e = snd_pcm_hw_params_set_period_size_near(p, h, period, 0)) < 0) { snd_pcm_close(p); goto fail; }
    buf = *period * 3; snd_pcm_hw_params_set_buffer_size_near(p, h, &buf);
    if ((e = snd_pcm_hw_params(p, h)) < 0) { snd_pcm_close(p); goto fail; }
    snd_pcm_hw_params_get_period_size(h, period, 0); snd_pcm_hw_params_get_buffer_size(h, &buf);
    buf_frames = (int)(buf * 48000 / rate); return p;
fail:
    snprintf(sound_msg, sizeof sound_msg, "no sound (%s)", snd_strerror(e)); return NULL;
}
static void *sound_thread(void *a) {
    (void)a; snd_pcm_uframes_t period; snd_pcm_t *p = NULL;
    const char *dev = getenv("FROST_PCM"); if (!dev) dev = "default";
    for (int i = 0; i < 10 && !(p = open_pcm(dev, &period)); i++) sleep(1); /* the driver can appear late */
    if (!p) return NULL;
    go_realtime(70); sound_ok = true;
    static const int scale[] = {0, 3, 5, 7, 10}; /* minor pentatonic: every pad sounds fine together */
    double ph[PADS] = {0}, inc[PADS]; float env[PADS] = {0};
    for (int i = 0; i < PADS; i++) { int n = 45 + scale[i % 5] + 12 * (i / 5); inc[i] = 440.0 * pow(2, (n - 69) / 12.0) / 48000; }
    int16_t *out = calloc(period * 2, sizeof *out); float lp = 0;
    for (;;) {
        for (snd_pcm_uframes_t f = 0; f < period; f++) {
            float mix = 0;
            for (int i = 0; i < PADS; i++) {
                bool on = held[i] > 0 || strike[i] > 0;
                if (on) { env[i] += (1 - env[i]) * 0.01f; } else env[i] *= 0.9997f;
                if (env[i] < 0.0005f) { env[i] = 0; continue; }
                ph[i] += inc[i]; if (ph[i] >= 1) ph[i] -= 1;
                mix += env[i] * (float)(4 * fabs(ph[i] - 0.5) - 1);
            }
            lp += (mix * 0.14f - lp) * 0.35f;
            out[2 * f] = out[2 * f + 1] = (int16_t)(tanhf(lp) * 24000);
        }
        for (int i = 0; i < PADS; i++) if (strike[i] > 0) strike[i]--; /* very short taps still sound */
        snd_pcm_sframes_t r = snd_pcm_writei(p, out, period);
        if (r < 0) { xruns++; if (snd_pcm_recover(p, (int)r, 1) < 0) usleep(20000); }
    }
    return NULL;
}

/* ---------- deep sleep is blocked only while playing ---------- */
static int pm_fd = -1; static long long last_touch;
static void play_mode(void) {
    bool want = last_touch && now_ns() - last_touch < 30 * NS;
    if (want && pm_fd < 0) { pm_fd = open("/dev/cpu_dma_latency", O_WRONLY | O_CLOEXEC); int32_t z = 0; if (pm_fd >= 0 && write(pm_fd, &z, 4) != 4) { close(pm_fd); pm_fd = -1; } }
    if (!want && pm_fd >= 0) { close(pm_fd); pm_fd = -1; }
}

/* ---------- helpers ---------- */
static int run(char *const argv[], char *out, size_t cap) {
    int fd[2]; if (pipe2(fd, O_CLOEXEC)) return -1;
    pid_t pid = fork();
    if (pid == 0) { dup2(fd[1], 1); dup2(fd[1], 2); int n = open("/dev/null", O_RDONLY); dup2(n, 0); execvp(argv[0], argv); _exit(127); }
    close(fd[1]); size_t n = 0; char b[512]; ssize_t r;
    while ((r = read(fd[0], b, sizeof b)) > 0) for (ssize_t i = 0; i < r && out && n + 1 < cap; i++) out[n++] = b[i];
    if (out && cap) out[n] = 0;
    close(fd[0]); int st = -1; if (pid > 0) waitpid(pid, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}
static _Atomic bool dirty = true;

/* ---------- numbers on screen ---------- */
static struct { long used, total; int procs, batt; char ip[48], boot[64]; long long recent[10]; int ri; } st = {.batt = -1};
static void *boot_job(void *a) { (void)a; char o[1024];
    for (int i = 0; i < 30; i++) { sleep(3); if (run((char *[]){"systemd-analyze", "time", NULL}, o, sizeof o) == 0) { char *e = strstr(o, "= "); if (e) { sscanf(e + 2, "%60[^\n]", st.boot); size_t n = strlen(st.boot); while (n && st.boot[n - 1] == ' ') st.boot[--n] = 0; dirty = true; break; } } }
    return NULL; }
static void refresh(void) {
    FILE *f = fopen("/proc/meminfo", "r"); char l[160]; long tot = 0, av = 0, v;
    if (f) { while (fgets(l, sizeof l, f)) { if (sscanf(l, "MemTotal: %ld", &v) == 1) tot = v; if (sscanf(l, "MemAvailable: %ld", &v) == 1) av = v; } fclose(f); }
    st.total = tot / 1024; st.used = (tot - av) / 1024; st.procs = 0;
    DIR *d = opendir("/proc"); struct dirent *e; if (d) { while ((e = readdir(d))) if (e->d_name[0] >= '0' && e->d_name[0] <= '9') st.procs++; closedir(d); }
    st.batt = -1; d = opendir("/sys/class/power_supply");
    if (d) { while ((e = readdir(d))) { char p[400], k[16] = ""; snprintf(p, sizeof p, "/sys/class/power_supply/%s/scope", e->d_name); if ((f = fopen(p, "r"))) { if (fscanf(f, "%15s", k) != 1) k[0] = 0; fclose(f); } if (!strcmp(k, "Device")) continue; snprintf(p, sizeof p, "/sys/class/power_supply/%s/capacity", e->d_name); if ((f = fopen(p, "r"))) { int c; if (fscanf(f, "%d", &c) == 1) st.batt = c; fclose(f); } } closedir(d); }
    st.ip[0] = 0; struct ifaddrs *ifs, *i;
    if (!getifaddrs(&ifs)) { for (i = ifs; i; i = i->ifa_next) if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET && strcmp(i->ifa_name, "lo")) inet_ntop(AF_INET, &((struct sockaddr_in *)i->ifa_addr)->sin_addr, st.ip, sizeof st.ip); freeifaddrs(ifs); }
}
static long long recent_worst(void) { long long m = 0; for (int i = 0; i < 10; i++) if (st.recent[i] > m) m = st.recent[i]; return m; }
static const char *report_path(const char *ext) { static char b[2][300]; static int i; i ^= 1; const char *h = getenv("HOME"); snprintf(b[i], sizeof b[i], "%s/timing-report%s", h ? h : "/tmp", ext); return b[i]; }
static void report(void) {
    FILE *f = fopen(report_path(".tmp"), "w"); if (!f) return; long long n = late_n;
    fprintf(f, "memory_used_mb %ld\nmemory_total_mb %ld\nprocesses %d\nstartup %s\nrealtime %s\ntimer_wakeups %lld\ntimer_average_late_us %.1f\ntimer_worst_10s_us %.1f\ntimer_worst_us %.1f\ntimer_over_1ms %lld\nsound %s\nsound_buffer_ms %.1f\nsound_dropouts %d\nbattery %d\n",
        st.used, st.total, st.procs, st.boot, timing_rt ? "yes" : "no", n, n ? late_sum / 1e3 / n : 0, recent_worst() / 1e3, all_worst / 1e3, (long long)over_ms, sound_ok ? "ok" : sound_msg, buf_frames / 48.0, (int)xruns, st.batt);
    fclose(f); rename(report_path(".tmp"), report_path(".txt"));
}

/* ---------- drawing ---------- */
static SDL_Window *win; static SDL_Renderer *ren; static TTF_TextEngine *eng; static TTF_Font *fb, *fm, *fs; static int W = 1920, H = 1200; static float S = 1;
typedef struct { Uint8 r, g, b; } C;
static const C BG = {12, 20, 28}, PANEL = {21, 33, 44}, PAD = {34, 55, 71}, HIT = {142, 220, 240}, INK = {232, 242, 247}, DIM = {145, 168, 182}, WARN = {255, 190, 110};
static void box(SDL_FRect r, C c) { SDL_SetRenderDrawColor(ren, c.r, c.g, c.b, 255); SDL_RenderFillRect(ren, &r); }
static float text(TTF_Font *f, const char *s, float x, float y, C c, int align) {
    if (!s || !*s) return 0;
    TTF_Text *t = TTF_CreateText(eng, f, s, 0); if (!t) return 0; int w = 0, h = 0; TTF_GetTextSize(t, &w, &h);
    TTF_SetTextColor(t, c.r, c.g, c.b, 255); TTF_DrawRendererText(t, align == 1 ? x - w / 2.f : align == 2 ? x - w : x, y); TTF_DestroyText(t); return (float)w;
}
enum { B_RESET, B_CLOSE, NB };
static SDL_FRect btn[NB], padr[PADS]; static bool quit;
static bool in(SDL_FRect r, float x, float y) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }
static void button(SDL_FRect r, const char *s, C bg, C fg) { box(r, bg); text(fm, s, r.x + r.w / 2, r.y + r.h / 2 - 17 * S, fg, 1); }
static void layout(void) {
    float side = 470 * S, m = 24 * S, top = 96 * S, g = 14 * S, gw = W - side - 3 * m, gh = H - top - m;
    float pwid = (gw - g * (COLS - 1)) / COLS, ph = (gh - g * (ROWS - 1)) / ROWS;
    for (int i = 0; i < PADS; i++) padr[i] = (SDL_FRect){m + (i % COLS) * (pwid + g), top + (ROWS - 1 - i / COLS) * (ph + g), pwid, ph};
    float x = W - side - m, bh = 74 * S, y = H - m - 2 * bh - g;
    btn[B_RESET] = (SDL_FRect){x, y, side, bh}; btn[B_CLOSE] = (SDL_FRect){x, y + bh + g, side, bh};
}
typedef struct { bool used; SDL_FingerID id; int pad; } Finger; static Finger fing[16];
static void draw(void) {
    char b[160]; SDL_SetRenderDrawColor(ren, BG.r, BG.g, BG.b, 255); SDL_RenderClear(ren); layout();
    text(fb, "Permafrost", 24 * S, 22 * S, INK, 0); text(fm, "Timing Test", 310 * S, 36 * S, DIM, 0);
    for (int i = 0; i < PADS; i++) box(padr[i], held[i] > 0 ? HIT : PAD);
    float x = btn[B_RESET].x, w = btn[B_RESET].w, y = 96 * S; box((SDL_FRect){x, y, w, btn[B_RESET].y - y - 24 * S}, PANEL);
    float px = x + 24 * S, rx = x + w - 24 * S; y += 20 * S;
    int touches = 0; for (int i = 0; i < 16; i++) touches += fing[i].used;
    long long n = late_n, rw = recent_worst(), aw = all_worst;
#define ROW(label, col, ...) do { snprintf(b, sizeof b, __VA_ARGS__); text(fs, label, px, y, DIM, 0); text(fm, b, rx, y - 4 * S, col, 2); y += 47 * S; } while (0)
    ROW("Fingers down", INK, "%d", touches);
    if (n) { ROW("Timer, average late", INK, "%.3f ms", late_sum / 1e6 / n); ROW("Worst, last 10 s", rw > 1000000 ? WARN : INK, "%.3f ms", rw / 1e6); ROW("Worst since reset", aw > 1000000 ? WARN : INK, "%.3f ms", aw / 1e6); }
    else { ROW("Timer", DIM, "starting"); y += 94 * S; }
    ROW("Real-time priority", timing_rt ? INK : WARN, "%s", timing_rt ? "on" : "off"); ROW("Deep sleep", INK, "%s", pm_fd >= 0 ? "blocked" : "allowed");
    if (sound_ok) { ROW("Sound buffer", INK, "%.1f ms", buf_frames / 48.0); ROW("Sound dropouts", xruns ? WARN : INK, "%d", (int)xruns); } else { ROW("Sound", WARN, "%s", sound_msg); y += 47 * S; }
    ROW("Memory used", INK, "%ld of %ld MB", st.used, st.total); ROW("Processes", INK, "%d", st.procs); ROW("Startup", INK, "%s", st.boot[0] ? st.boot : "measuring");
    if (st.batt >= 0) ROW("Battery", INK, "%d%%", st.batt);
    ROW("Network", INK, "%s", st.ip[0] ? st.ip : "not connected");
    button(btn[B_RESET], "Reset timing", PAD, INK); button(btn[B_CLOSE], "Close", PAD, INK);
    SDL_RenderPresent(ren);
}

/* ---------- touch ---------- */
static int pad_at(float x, float y) { for (int i = 0; i < PADS; i++) if (in(padr[i], x, y)) return i; return -1; }
static void press(float x, float y) {
    if (in(btn[B_CLOSE], x, y)) quit = true;
    if (in(btn[B_RESET], x, y)) { all_worst = sec_worst = late_sum = late_n = over_ms = 0; xruns = 0; memset(st.recent, 0, sizeof st.recent); }
}
static void finger(int type, SDL_FingerID id, float x, float y) { /* type: 0 down, 1 move, 2 up */
    Finger *f = NULL; for (int i = 0; i < 16; i++) if (fing[i].used && fing[i].id == id) f = &fing[i];
    last_touch = now_ns();
    if (type == 0) { if (!f) for (int i = 0; i < 16 && !f; i++) if (!fing[i].used) f = &fing[i]; if (!f) return; *f = (Finger){true, id, pad_at(x, y)}; if (f->pad >= 0) { held[f->pad]++; strike[f->pad] = 12; } else press(x, y); }
    else if (f && type == 1) { int p = pad_at(x, y); if (p != f->pad) { if (f->pad >= 0) held[f->pad]--; f->pad = p; if (p >= 0) { held[p]++; strike[p] = 12; } } else return; }
    else if (f) { if (f->pad >= 0) held[f->pad]--; f->used = false; }
    play_mode(); dirty = true;
}

int main(void) {
    mlockall(MCL_CURRENT);
    SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "0"); SDL_SetHint(SDL_HINT_MOUSE_TOUCH_EVENTS, "0"); SDL_SetHint(SDL_HINT_VIDEO_ALLOW_SCREENSAVER, "0");
    if (!SDL_Init(SDL_INIT_VIDEO) || !TTF_Init()) { fprintf(stderr, "start: %s\n", SDL_GetError()); return 1; }
    SDL_SetAppMetadata("Timing Test", "0.2", "frost-test");
    /* start at the screen's own size: on a scaled screen, asking for more leaves SDL drawing past the edges */
    SDL_Rect scr; if (SDL_GetDisplayBounds(SDL_GetPrimaryDisplay(), &scr) && scr.w > 0 && scr.h > 0) { W = scr.w; H = scr.h; }
    if (!SDL_CreateWindowAndRenderer("Timing Test", W, H, SDL_WINDOW_FULLSCREEN | SDL_WINDOW_HIGH_PIXEL_DENSITY, &win, &ren)) { fprintf(stderr, "window: %s\n", SDL_GetError()); return 1; }
    SDL_SetRenderVSync(ren, 1); fprintf(stderr, "frost-test: video %s, renderer %s\n", SDL_GetCurrentVideoDriver(), SDL_GetRendererName(ren)); eng = TTF_CreateRendererTextEngine(ren);
    pthread_t t; pthread_create(&t, NULL, timing_thread, NULL); pthread_create(&t, NULL, sound_thread, NULL); pthread_create(&t, NULL, boot_job, NULL);
    const char *font = getenv("FROST_FONT"); if (!font) font = "/usr/share/permafrost/font.ttf"; int lw = 0, lh = 0; long long tick = 0; int ticks = 0;
    for (;;) {
        SDL_Event e; bool got = SDL_WaitEventTimeout(&e, 200);
        while (got) {
            switch (e.type) {
            case SDL_EVENT_QUIT: report(); return 0;
            case SDL_EVENT_FINGER_DOWN: finger(0, e.tfinger.fingerID, e.tfinger.x * W, e.tfinger.y * H); break;
            case SDL_EVENT_FINGER_MOTION: finger(1, e.tfinger.fingerID, e.tfinger.x * W, e.tfinger.y * H); break;
            case SDL_EVENT_FINGER_UP: case SDL_EVENT_FINGER_CANCELED: finger(2, e.tfinger.fingerID, 0, 0); break;
            case SDL_EVENT_MOUSE_BUTTON_DOWN: case SDL_EVENT_MOUSE_BUTTON_UP: { float d = SDL_GetWindowPixelDensity(win); finger(e.type == SDL_EVENT_MOUSE_BUTTON_UP ? 2 : 0, (SDL_FingerID)-2, e.button.x * d, e.button.y * d); break; }
            case SDL_EVENT_KEY_DOWN: if (e.key.key == SDLK_ESCAPE) quit = true; break;
            default: if (e.type >= SDL_EVENT_WINDOW_FIRST && e.type <= SDL_EVENT_WINDOW_LAST) dirty = true;
            }
            got = SDL_PollEvent(&e);
        }
        SDL_GetRenderOutputSize(ren, &W, &H);
        if (W != lw || H != lh) { lw = W; lh = H; S = SDL_min(W / 1920.f, H / 1200.f); if (fb) { TTF_CloseFont(fb); TTF_CloseFont(fm); TTF_CloseFont(fs); }
            fb = TTF_OpenFont(font, 48 * S); fm = TTF_OpenFont(font, 28 * S); fs = TTF_OpenFont(font, 23 * S); if (!fb || !fm || !fs) { fprintf(stderr, "font: %s\n", SDL_GetError()); return 1; } dirty = true; }
        if (quit) { report(); return 0; }
        long long nw = now_ns();
        if (nw - tick >= NS) { tick = nw; st.recent[st.ri] = atomic_exchange(&sec_worst, 0); st.ri = (st.ri + 1) % 10; refresh(); play_mode(); if (++ticks % 10 == 0) report(); dirty = true; }
        if (atomic_exchange(&dirty, false)) draw();
    }
}
