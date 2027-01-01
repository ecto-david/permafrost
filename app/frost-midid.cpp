/* Permafrost MIDI engine. Runs in the background and keeps every chosen MIDI device on the same clock.
   - This tablet leads. Ableton and Shove join through Ableton Link.
   - Apps talk to it with one JSON object per line on $XDG_RUNTIME_DIR/frost-midi.sock
   Only clock, start/stop and status. It never passes notes between devices. */
#include <ableton/Link.hpp>
#include <alsa/asoundlib.h>
#include <nlohmann/json.hpp>

#include <cmath>
#include <csignal>
#include <deque>
#include <fcntl.h>
#include <fstream>
#include <map>
#include <mutex>
#include <poll.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>

using json = nlohmann::json;
using us = std::chrono::microseconds;

struct Device {
    std::string id, port_name; int client = -1, port = -1; bool can_out = false, can_in = false, online = false, held = false;
    /* settings, remembered */
    std::string name, color; bool clock = true, transport = true; double offset_ms = 0, rate = 1;
    std::string kind; bool apart = false; /* kind "fm1": an FM-1, whatever its firmware calls it. apart: was connected together with another one, so it is a unit of its own */
    /* sending */
    int out = -1; long long tick = LLONG_MIN; bool started = false; double start_beat = 0;
    /* what it sends us */
    long long last_us = 0, notes = 0, clock_us = 0, sensing_us = 0; std::deque<long long> clocks; bool playing_in = false; std::string model; std::string sysex;
};

static std::mutex M; static std::map<std::string, Device> devs; static snd_seq_t *sout, *sin_; static int in_port, in_queue;
static ableton::Link *lnk; static double my_tempo = 120, quantum = 4; static bool lead = true, idle_clock = true, net_sync = true;
enum Mode { STOPPED, PLAYING }; static Mode mode = STOPPED; static double launch_beat = 0, stop_beat = 0; static bool resume = false;
static json setups = json::object(); static std::string conf, setup_name; static bool dirty = false; static volatile sig_atomic_t quit = 0;
static const bool testing = getenv("FROST_MIDI_TEST"); /* lets the tests use pretend devices */
static double late_max = 0, late_sum = 0; static long long late_n = 0; static pid_t awake = 0; static std::map<int, std::string> holds; /* app socket -> held device */
static long long fm1_until = 0; /* the FM-1 app has just installed something: a device never seen before is the FM-1 until then */

static long long mono_us() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000LL + t.tv_nsec / 1000; }

/* ---------- sending ---------- */
static void send(Device &d, int type, int value = 0) {
    if (d.out < 0) return;
    snd_seq_event_t e; snd_seq_ev_clear(&e); e.type = type; snd_seq_ev_set_source(&e, d.out); snd_seq_ev_set_subs(&e); snd_seq_ev_set_direct(&e);
    if (type == SND_SEQ_EVENT_SONGPOS) { snd_seq_ev_set_fixed(&e); e.data.control.value = value; }
    if (type == SND_SEQ_EVENT_CONTROLLER) { snd_seq_ev_set_fixed(&e); e.data.control.channel = value >> 8; e.data.control.param = value & 127; }
    snd_seq_event_output_direct(sout, &e);
}
static void send_sysex(Device &d, const std::vector<unsigned char> &b) {
    if (d.out < 0) return;
    snd_seq_event_t e; snd_seq_ev_clear(&e); snd_seq_ev_set_source(&e, d.out); snd_seq_ev_set_subs(&e); snd_seq_ev_set_direct(&e);
    snd_seq_ev_set_sysex(&e, b.size(), (void *)b.data()); snd_seq_event_output_direct(sout, &e);
}

/* The clock itself: a high-priority loop that never waits for apps, files or the network */
static void clock_loop() {
    sched_param p{}; p.sched_priority = 80; if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &p)) fprintf(stderr, "clock: no real-time priority\n");
    while (!quit) {
        long long next = 5000;
        {
            std::lock_guard<std::mutex> g(M);
            auto st = lnk->captureAudioSessionState(); const long long now = lnk->clock().micros().count();
            for (auto &kv : devs) {
                Device &d = kv.second; if (!d.online || d.held || d.out < 0) continue;
                const double off = d.offset_ms * 1000; const us at(now - (long long)off);
                if (mode == PLAYING && d.transport && !d.started) {
                    double due = st.timeAtBeat(d.start_beat, quantum).count() + off - now;
                    if (due <= 3000) { /* start goes just ahead of the clock tick that lands on the bar */
                        if (due < -20000) { d.start_beat = (std::floor(st.beatAtTime(at, quantum) / quantum) + 1) * quantum; }
                        else {
                            if (resume && d.start_beat > 0) { send(d, SND_SEQ_EVENT_SONGPOS, (int)std::lround(d.start_beat * 4 * d.rate) & 16383); send(d, SND_SEQ_EVENT_CONTINUE); } else send(d, SND_SEQ_EVENT_START);
                            d.started = true;
                        }
                    } else next = std::min(next, (long long)(due - 3000));
                }
                if (!d.clock || (mode == STOPPED && !idle_clock)) { d.tick = LLONG_MIN; continue; }
                const double per = 24 * d.rate, pos = st.beatAtTime(at, quantum) * per; const long long k = (long long)std::floor(pos + 1e-6);
                if (d.tick == LLONG_MIN || k < d.tick || k > d.tick + 3) d.tick = k - (d.tick != LLONG_MIN && k > d.tick ? 1 : 0);
                if (k > d.tick) {
                    double late = now - (st.timeAtBeat((d.tick + 1) / per, quantum).count() + off);
                    send(d, SND_SEQ_EVENT_CLOCK); d.tick++;
                    if (late >= 0 && late < 100000) { late_max = std::max(late_max, late); late_sum += late; late_n++; }
                }
                next = std::min(next, (long long)(st.timeAtBeat((d.tick + 1) / per, quantum).count() + off - now));
            }
        }
        if (next < 20) next = 20;
        timespec t{0, (long)next * 1000}; clock_nanosleep(CLOCK_MONOTONIC, 0, &t, nullptr);
    }
}

/* ---------- settings ---------- */
static json dev_settings(const Device &d) { return {{"name", d.name}, {"color", d.color}, {"clock", d.clock}, {"transport", d.transport}, {"offset", d.offset_ms}, {"rate", d.rate}, {"kind", d.kind}, {"apart", d.apart}}; }
static std::string kind_of(std::string n) { for (char &c : n) c = tolower((unsigned char)c); for (const char *k : {"fm-1", "fm1", "minifm", "felucca"}) if (n.find(k) != std::string::npos) return "fm1"; return ""; }
static bool changed(const Device &d) { return !d.clock || !d.transport || d.offset_ms != 0 || d.rate != 1 || d.name != d.id; }
static bool matches(const Device &d, const std::string &m) { return d.id.find(m) != std::string::npos || (m == "FM-1" && d.kind == "fm1"); }
static void dev_apply(Device &d, const json &j) {
    if (j.contains("name") && j["name"].is_string()) d.name = j["name"].get<std::string>().substr(0, 40);
    if (j.contains("color") && j["color"].is_string()) d.color = j["color"];
    if (j.contains("clock") && j["clock"].is_boolean()) d.clock = j["clock"];
    if (j.contains("transport") && j["transport"].is_boolean()) d.transport = j["transport"];
    if (j.contains("offset") && j["offset"].is_number()) d.offset_ms = std::clamp(j["offset"].get<double>(), -250.0, 250.0);
    if (j.contains("rate") && j["rate"].is_number()) { double r = j["rate"]; if (r == .5 || r == 1 || r == 2) d.rate = r; }
}
static void save() {
    json j = {{"tempo", my_tempo}, {"quantum", quantum}, {"lead", lead}, {"idle_clock", idle_clock}, {"net_sync", net_sync}, {"setups", setups}, {"setup", setup_name}, {"devices", json::object()}};
    for (auto &kv : devs) j["devices"][kv.first] = dev_settings(kv.second);
    std::string tmp = conf + ".new"; { std::ofstream f(tmp); f << j.dump(1, ' ', false, json::error_handler_t::replace); if (!f.good()) return; } rename(tmp.c_str(), conf.c_str()); dirty = false;
}
static void load() {
    std::ifstream f(conf); if (!f) return; json j = json::parse(f, nullptr, false);
    if (!j.is_object()) { rename(conf.c_str(), (conf + ".broken").c_str()); return; }
    try {
        my_tempo = std::clamp(j.value("tempo", 120.0), 20.0, 300.0); quantum = std::clamp(j.value("quantum", 4.0), 1.0, 16.0); lead = j.value("lead", true); idle_clock = j.value("idle_clock", true); net_sync = j.value("net_sync", true);
        setups = j.value("setups", json::object()); setup_name = j.value("setup", "");
        for (auto &kv : j["devices"].items()) { Device d; d.id = kv.key(); dev_apply(d, kv.value()); d.kind = kv.value().value("kind", ""); if (d.kind.empty()) d.kind = kind_of(d.id); d.apart = kv.value().value("apart", false); devs[d.id] = d; }
    } catch (const std::exception &e) { fprintf(stderr, "settings: %s\n", e.what()); }
}

/* ---------- devices ---------- */
static const char *COLORS[] = {"#8fdcf0", "#f0b48f", "#a5e08c", "#e08cc8", "#f0e08f", "#9c9cf0", "#f08f8f", "#8ff0c8"};
static void subscribe(snd_seq_t *s, int fc, int fp, int tc, int tp, bool stamp, bool on) {
    snd_seq_port_subscribe_t *u; snd_seq_port_subscribe_alloca(&u); snd_seq_addr_t a{(unsigned char)fc, (unsigned char)fp}, b{(unsigned char)tc, (unsigned char)tp};
    snd_seq_port_subscribe_set_sender(u, &a); snd_seq_port_subscribe_set_dest(u, &b);
    if (stamp) { snd_seq_port_subscribe_set_queue(u, in_queue); snd_seq_port_subscribe_set_time_update(u, 1); snd_seq_port_subscribe_set_time_real(u, 1); }
    int r = on ? snd_seq_subscribe_port(s, u) : snd_seq_unsubscribe_port(s, u); if (r < 0 && on && r != -EBUSY) fprintf(stderr, "connect %d:%d: %s\n", tc, tp, snd_strerror(r));
}
static void attach(Device &d, bool on) {
    if (d.can_out && d.out >= 0) subscribe(sout, snd_seq_client_id(sout), d.out, d.client, d.port, false, on);
    if (d.can_in) subscribe(sin_, d.client, d.port, snd_seq_client_id(sin_), in_port, true, on);
    d.tick = LLONG_MIN;
}
static void join(Device &d) { /* fall in with the others on the next bar */
    d.started = false; if (mode != PLAYING) return;
    auto st = lnk->captureAppSessionState(); double b = st.beatAtTime(lnk->clock().micros() - us((long long)(d.offset_ms * 1000)), quantum);
    d.start_beat = b < launch_beat ? launch_beat : (std::floor(b / quantum + 1e-3) + 1) * quantum;
}
using Ports = std::map<std::string, std::array<int, 4>>;
static void same_unit(Device &d, bool brand_new, const Ports &now) { /* an FM-1 with other firmware has another name: give it the settings it had, and drop the old name */
    if (d.kind != "fm1") return;
    auto here = [&](const Device &o) { return o.online || now.count(o.id); }; Device *from = nullptr;
    for (auto &kv : devs) { Device &o = kv.second; if (&o == &d || o.kind != "fm1" || !here(o)) continue;
        auto it = now.find(o.id); if ((it != now.end() ? it->second[0] : o.client) == d.client) from = &o; else { d.apart = o.apart = true; dirty = true; } } // another port of the same one, or a second FM-1
    if (d.apart) return;
    if (!from) for (auto &kv : devs) { Device &o = kv.second; if (&o != &d && o.kind == "fm1" && !o.apart && (!from || (changed(o) && !changed(*from)))) from = &o; }
    if (!from) return;
    if (brand_new || (!here(*from) && !changed(d) && changed(*from))) { d.clock = from->clock; d.transport = from->transport; d.offset_ms = from->offset_ms; d.rate = from->rate; d.color = from->color; if (from->name != from->id) d.name = from->name; dirty = true; }
    for (auto it = devs.begin(); it != devs.end();) { Device &o = it->second; if (&o != &d && o.kind == "fm1" && !o.apart && !here(o)) { it = devs.erase(it); dirty = true; } else ++it; }
}
static void identify(Device &d) { if (d.can_in && d.can_out && !d.held) send_sysex(d, {0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7}); }
static void scan() {
    Ports now; std::map<std::string, std::string> pn; std::map<std::string, int> seen;
    snd_seq_client_info_t *ci; snd_seq_port_info_t *pi; snd_seq_client_info_alloca(&ci); snd_seq_port_info_alloca(&pi); snd_seq_client_info_set_client(ci, -1);
    while (snd_seq_query_next_client(sin_, ci) >= 0) {
        int c = snd_seq_client_info_get_client(ci); bool hw = snd_seq_client_info_get_type(ci) == SND_SEQ_KERNEL_CLIENT && snd_seq_client_info_get_card(ci) >= 0;
        if (!hw && !(testing && !strncmp(snd_seq_client_info_get_name(ci), "TEST ", 5))) continue;
        int ports = 0; snd_seq_port_info_set_client(pi, c); snd_seq_port_info_set_port(pi, -1); while (snd_seq_query_next_port(sin_, pi) >= 0) ports++;
        snd_seq_port_info_set_client(pi, c); snd_seq_port_info_set_port(pi, -1);
        while (snd_seq_query_next_port(sin_, pi) >= 0) {
            unsigned cap = snd_seq_port_info_get_capability(pi); bool o = cap & SND_SEQ_PORT_CAP_SUBS_WRITE, i = cap & SND_SEQ_PORT_CAP_SUBS_READ; if (!o && !i) continue;
            std::string cn = snd_seq_client_info_get_name(ci), p = snd_seq_port_info_get_name(pi), label = ports > 1 ? (p.rfind(cn, 0) == 0 ? p : cn + " " + p) : cn;
            std::string id = label; int n = ++seen[label]; if (n > 1) id += " #" + std::to_string(n);
            now[id] = {c, snd_seq_port_info_get_port(pi), o, i}; pn[id] = id;
        }
    }
    std::vector<Device *> fresh;
    {
        std::lock_guard<std::mutex> g(M);
        for (auto &kv : devs) { Device &d = kv.second; auto it = now.find(kv.first);
            if (d.online && (it == now.end() || it->second[0] != d.client || it->second[1] != d.port)) { d.online = false; d.started = false; d.clocks.clear(); d.playing_in = false; if (d.out >= 0) snd_seq_delete_simple_port(sout, d.out); d.out = -1; } }
        for (auto &kv : now) {
            bool brand_new = !devs.count(kv.first); Device &d = devs[kv.first]; if (d.online) continue;
            if (brand_new) { d.id = kv.first; d.name = pn[kv.first]; d.color = COLORS[(devs.size() - 1) % 8]; d.kind = kind_of(d.id); if (d.kind.empty() && d.id.find("EP-133") == std::string::npos && mono_us() < fm1_until) d.kind = "fm1"; dirty = true; }
            if (d.kind == "fm1") fm1_until = 0;
            d.client = kv.second[0]; d.port = kv.second[1]; d.can_out = kv.second[2]; d.can_in = kv.second[3]; d.model.clear(); same_unit(d, brand_new, now);
            if (d.can_out) d.out = snd_seq_create_simple_port(sout, d.name.c_str(), SND_SEQ_PORT_CAP_READ | SND_SEQ_PORT_CAP_SUBS_READ, SND_SEQ_PORT_TYPE_MIDI_GENERIC | SND_SEQ_PORT_TYPE_APPLICATION);
            d.online = true; for (auto &h : holds) if (matches(d, h.second)) d.held = true;
            if (!d.held) attach(d, true);
            join(d); if (!d.held) fresh.push_back(&d);
        }
    }
    if (!fresh.empty()) { usleep(150000); std::lock_guard<std::mutex> g(M); for (auto *d : fresh) identify(*d); }
}
static const std::map<std::string, std::string> MAKERS = {{"41", "Roland"}, {"42", "Korg"}, {"43", "Yamaha"}, {"44", "Casio"}, {"47", "Akai"}, {"01", "Sequential"}, {"04", "Moog"}, {"06", "Lexicon"}, {"07", "Kurzweil"}, {"0F", "Ensoniq"}, {"18", "E-mu"}, {"33", "Clavia"}, {"3E", "Waldorf"},
    {"002076", "Teenage Engineering"}, {"00206B", "Arturia"}, {"002029", "Novation"}, {"00203C", "Elektron"}, {"002032", "Behringer"}, {"000E", "Alesis"}, {"002033", "Access"}, {"00210D", "Hydrasynth"}, {"002109", "Native Instruments"}, {"002131", "Dreadbox"}};
static void got_sysex(Device &d, const std::string &s) {
    if (s.size() < 11 || (unsigned char)s[1] != 0x7E || s[3] != 6 || s[4] != 2) return;
    size_t i = 5; char h[8]; std::string mk; if (s[5] == 0) { snprintf(h, 8, "00%02X%02X", s[6], s[7]); mk = h; i = 8; } else { snprintf(h, 8, "%02X", s[5]); mk = h; i = 6; }
    auto it = MAKERS.find(mk); d.model = it != MAKERS.end() ? it->second : "Maker " + mk;
    if (s.size() >= i + 9) { std::string v; bool txt = true; for (size_t k = i + 4; k < i + 8; k++) if (s[k] < 32) txt = false;
        for (size_t k = i + 4; k < i + 8; k++) { if (txt) v += s[k]; else v += (k > i + 4 ? "." : "") + std::to_string((int)s[k]); } if (v != "0.0.0.0") d.model += ", firmware " + v; } // the KO II answers with zeros, which says nothing
}
static void on_event(snd_seq_event_t *e) {
    if (e->source.client == SND_SEQ_CLIENT_SYSTEM) return;
    std::lock_guard<std::mutex> g(M); Device *d = nullptr; for (auto &kv : devs) if (kv.second.online && kv.second.client == e->source.client && kv.second.port == e->source.port) d = &kv.second;
    if (!d) return;
    long long now = mono_us(), ts = e->time.time.tv_sec * 1000000LL + e->time.time.tv_nsec / 1000;
    switch (e->type) {
        case SND_SEQ_EVENT_CLOCK: d->clocks.push_back(ts); if (d->clocks.size() > 97) d->clocks.pop_front(); d->clock_us = now; return;
        case SND_SEQ_EVENT_SENSING: d->sensing_us = now; return;
        case SND_SEQ_EVENT_START: case SND_SEQ_EVENT_CONTINUE: d->playing_in = true; break;
        case SND_SEQ_EVENT_STOP: d->playing_in = false; break;
        case SND_SEQ_EVENT_NOTEON: if (e->data.note.velocity) d->notes++; break;
        case SND_SEQ_EVENT_SYSEX: { std::string p((char *)e->data.ext.ptr, e->data.ext.len); if (!p.empty() && (unsigned char)p[0] == 0xF0) d->sysex.clear(); if (d->sysex.size() < 4096) d->sysex += p;
            if (!d->sysex.empty() && (unsigned char)d->sysex.back() == 0xF7) { got_sysex(*d, d->sysex); d->sysex.clear(); } break; }
        case SND_SEQ_EVENT_PORT_SUBSCRIBED: case SND_SEQ_EVENT_PORT_UNSUBSCRIBED: return;
    }
    d->last_us = now;
}

/* ---------- transport ---------- */
static void stay_awake(bool on) {
    if (on && !awake) { awake = fork(); if (!awake) { signal(SIGTERM, SIG_DFL); execlp("systemd-inhibit", "systemd-inhibit", "--what=sleep:handle-lid-switch:handle-power-key:idle", "--who=MIDI Brain", "--why=The clock is playing", "sleep", "infinity", nullptr); _exit(1); } setpgid(awake, awake); }
    else if (!on && awake > 0) { kill(-awake, SIGTERM); kill(awake, SIGTERM); waitpid(awake, nullptr, 0); awake = 0; }
}
static void play(bool cont) {
    { std::lock_guard<std::mutex> g(M);
        if (mode == PLAYING) { for (auto &kv : devs) if (kv.second.started && kv.second.transport) send(kv.second, SND_SEQ_EVENT_STOP); }
        resume = cont && stop_beat > 0; launch_beat = resume ? std::floor(stop_beat / quantum) * quantum : 0; }
    auto st = lnk->captureAppSessionState(); st.setTempo(my_tempo, lnk->clock().micros());
    st.setIsPlayingAndRequestBeatAtTime(true, lnk->clock().micros() + us(60000), launch_beat, quantum); lnk->commitAppSessionState(st);
    std::lock_guard<std::mutex> g(M); mode = PLAYING; for (auto &kv : devs) { kv.second.started = false; kv.second.start_beat = launch_beat; }
}
static void stop() {
    auto st = lnk->captureAppSessionState(); auto now = lnk->clock().micros();
    { std::lock_guard<std::mutex> g(M); if (mode == PLAYING) stop_beat = std::max(0.0, st.beatAtTime(now, quantum)); mode = STOPPED;
        for (auto &kv : devs) { Device &d = kv.second; if (d.online && !d.held && d.transport) send(d, SND_SEQ_EVENT_STOP); d.started = false; } }
    st.setIsPlaying(false, now); lnk->commitAppSessionState(st);
}
static void tempo(double b) { my_tempo = std::round(std::clamp(b, 20.0, 300.0) * 100) / 100; auto st = lnk->captureAppSessionState(); st.setTempo(my_tempo, lnk->clock().micros()); lnk->commitAppSessionState(st); dirty = true; }
static void tap() {
    static std::deque<long long> t; long long n = mono_us(); if (!t.empty() && n - t.back() > 2000000) t.clear(); t.push_back(n); if (t.size() > 8) t.pop_front();
    if (t.size() >= 4) tempo(60e6 * (t.size() - 1) / (t.back() - t.front()));
}
static void hold(int fd, const std::string &match) { std::lock_guard<std::mutex> g(M); holds[fd] = match;
    for (auto &kv : devs) { Device &d = kv.second; if (d.online && !d.held && matches(d, match)) { attach(d, false); d.held = true; d.started = false; } } }
static void release(int fd) { std::lock_guard<std::mutex> g(M); if (!holds.erase(fd)) return;
    for (auto &kv : devs) { Device &d = kv.second; if (!d.held) continue; bool still = false; for (auto &h : holds) if (matches(d, h.second)) still = true; if (!still) { d.held = false; if (d.online) attach(d, true); } } }

/* ---------- apps ---------- */
static json state() {
    auto st = lnk->captureAppSessionState(); auto lt = lnk->clock().micros(); long long now = mono_us(); std::lock_guard<std::mutex> g(M);
    json j = {{"tempo", st.tempo()}, {"playing", mode == PLAYING}, {"beat", st.beatAtTime(lt, quantum)}, {"quantum", quantum}, {"peers", lnk->numPeers()}, {"lead", lead}, {"idle_clock", idle_clock}, {"net_sync", net_sync}, {"setup", setup_name},
              {"late_max_us", late_max}, {"late_avg_us", late_n ? late_sum / late_n : 0}, {"ticks", late_n}, {"resume_beat", stop_beat}, {"setups", json::array()}, {"devices", json::array()}, {"warnings", json::array()}};
    for (auto &kv : setups.items()) j["setups"].push_back(kv.key());
    for (auto &kv : devs) {
        const Device &d = kv.second; json x = dev_settings(d); x["id"] = d.id; x["online"] = d.online; x["held"] = d.held; x["out"] = d.can_out; x["in"] = d.can_in; x["port"] = d.online ? std::to_string(d.client) + ":" + std::to_string(d.port) : "";
        x["started"] = d.started; x["model"] = d.model; x["notes"] = d.notes; x["ago_ms"] = d.last_us ? json((now - d.last_us) / 1000) : json(nullptr);
        bool clk = d.clock_us && now - d.clock_us < 500000 && d.clocks.size() > 24; x["sending_clock"] = clk; x["playing_in"] = d.playing_in && clk;
        if (clk) { double n = d.clocks.size() - 1, avg = (d.clocks.back() - d.clocks.front()) / n, v = 0; for (size_t i = 1; i < d.clocks.size(); i++) { double e = d.clocks[i] - d.clocks[i - 1] - avg; v += e * e; } x["in_bpm"] = 60e6 / (avg * 24); x["in_jitter_ms"] = std::sqrt(v / n) / 1000;
            if (d.clock) j["warnings"].push_back(d.name + " is also sending its own clock. Set it to follow external clock."); }
        x["sensing"] = d.sensing_us && now - d.sensing_us < 1000000; j["devices"].push_back(x);
    }
    return j;
}
static void command(int fd, const json &c) {
    std::string k = c.value("cmd", "");
    if (k == "play") play(false); else if (k == "continue") play(true); else if (k == "stop") stop(); else if (k == "tap") tap();
    else if (k == "toggle") { if (mode == PLAYING) stop(); else play(false); }
    else if (k == "tempo") tempo(c.at("bpm")); else if (k == "nudge") { /* slide everything a little, for matching a record by ear */
        double ms = std::clamp(c.at("ms").get<double>(), -50.0, 50.0); auto st = lnk->captureAppSessionState(); auto n = lnk->clock().micros(); st.forceBeatAtTime(st.beatAtTime(n, quantum), n + us((long long)(ms * 1000)), quantum); lnk->commitAppSessionState(st); }
    else if (k == "quantum") { std::lock_guard<std::mutex> g(M); quantum = std::clamp(c.at("beats").get<double>(), 1.0, 16.0); dirty = true; }
    else if (k == "option") { { std::lock_guard<std::mutex> g(M); lead = c.value("lead", lead); idle_clock = c.value("idle_clock", idle_clock); net_sync = c.value("net_sync", net_sync); } lnk->enable(net_sync); dirty = true; }
    else if (k == "set") { std::lock_guard<std::mutex> g(M); auto it = devs.find(c.at("id")); if (it == devs.end()) return; Device &d = it->second; bool was = d.transport; dev_apply(d, c); dirty = true; d.tick = LLONG_MIN;
        if (was && !d.transport && d.started) { send(d, SND_SEQ_EVENT_STOP); d.started = false; } if (!was && d.transport) join(d); }
    else if (k == "forget") { std::lock_guard<std::mutex> g(M); auto it = devs.find(c.at("id")); if (it != devs.end() && !it->second.online) { devs.erase(it); dirty = true; } }
    else if (k == "identify") { std::lock_guard<std::mutex> g(M); for (auto &kv : devs) if (kv.second.online) identify(kv.second); }
    else if (k == "silence") { std::lock_guard<std::mutex> g(M); for (auto &kv : devs) if (kv.second.online && !kv.second.held) for (int ch = 0; ch < 16; ch++) { send(kv.second, SND_SEQ_EVENT_CONTROLLER, ch << 8 | 123); send(kv.second, SND_SEQ_EVENT_CONTROLLER, ch << 8 | 120); } }
    else if (k == "hold") hold(fd, c.at("match")); else if (k == "release") release(fd);
    else if (k == "save_setup") { std::lock_guard<std::mutex> g(M); std::string n = c.at("name"); if (n.empty()) return; json s = {{"tempo", my_tempo}, {"quantum", quantum}, {"devices", json::object()}}; for (auto &kv : devs) s["devices"][kv.first] = dev_settings(kv.second); setups[n] = s; setup_name = n; dirty = true; }
    else if (k == "load_setup") { json s; { std::lock_guard<std::mutex> g(M); std::string n = c.at("name"); if (!setups.contains(n)) return; s = setups[n]; setup_name = n; quantum = s.value("quantum", 4.0);
            for (auto &kv : s["devices"].items()) { auto it = devs.find(kv.key()); if (it == devs.end()) { /* saved while the FM-1 ran other firmware */ std::string kd = kv.value().value("kind", ""); if (kd.empty()) kd = kind_of(kv.key()); if (kd != "fm1") continue; for (it = devs.begin(); it != devs.end(); ++it) if (it->second.kind == "fm1" && !s["devices"].contains(it->first)) break; if (it == devs.end()) continue; }
                Device &d = it->second; bool was = d.transport; std::string nm = d.name; dev_apply(d, kv.value()); if (it->first != kv.key() && d.name == kv.key()) d.name = nm; d.tick = LLONG_MIN; if (was && !d.transport && d.started) { send(d, SND_SEQ_EVENT_STOP); d.started = false; } if (!was && d.transport) join(d); } }
        tempo(s.value("tempo", my_tempo)); }
    else if (k == "delete_setup") { std::lock_guard<std::mutex> g(M); std::string n = c.at("name"); setups.erase(n); if (setup_name == n) setup_name.clear(); dirty = true; }
    else if (k == "fm1_next") { std::lock_guard<std::mutex> g(M); fm1_until = c.value("on", true) ? mono_us() + 240000000 : 0; }
    else if (k == "fm1_is") { std::lock_guard<std::mutex> g(M); auto it = devs.find(c.at("id")); if (it != devs.end() && it->second.kind.empty()) { it->second.kind = "fm1"; same_unit(it->second, false, {}); dirty = true; } }
    else if (k == "reset_timing") { std::lock_guard<std::mutex> g(M); late_max = late_sum = 0; late_n = 0; }
}

int main() {
    signal(SIGPIPE, SIG_IGN); signal(SIGTERM, [](int) { quit = 1; }); signal(SIGINT, [](int) { quit = 1; }); mlockall(MCL_CURRENT | MCL_FUTURE);
    const char *rt = getenv("XDG_RUNTIME_DIR"), *home = getenv("HOME"); if (!rt || !home) { fprintf(stderr, "needs XDG_RUNTIME_DIR and HOME\n"); return 1; }
    std::string dir = std::string(home) + "/.config"; mkdir(dir.c_str(), 0700); dir += "/permafrost"; mkdir(dir.c_str(), 0700); conf = dir + "/midi.json"; load();

    sockaddr_un a{}; a.sun_family = AF_UNIX; snprintf(a.sun_path, sizeof a.sun_path, "%s/frost-midi.sock", rt);
    int probe = socket(AF_UNIX, SOCK_STREAM, 0); if (!connect(probe, (sockaddr *)&a, sizeof a)) { fprintf(stderr, "already running\n"); return 0; } close(probe);
    unlink(a.sun_path); int ls = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0); umask(077); if (bind(ls, (sockaddr *)&a, sizeof a) || listen(ls, 8)) { perror("socket"); return 1; }

    if (snd_seq_open(&sout, "default", SND_SEQ_OPEN_OUTPUT, 0) < 0 || snd_seq_open(&sin_, "default", SND_SEQ_OPEN_INPUT, SND_SEQ_NONBLOCK) < 0) { fprintf(stderr, "MIDI is not available (snd-seq)\n"); return 1; }
    snd_seq_set_client_name(sout, "MIDI Brain"); snd_seq_set_client_name(sin_, "MIDI Brain listener"); snd_seq_set_client_pool_input(sin_, 1000);
    in_port = snd_seq_create_simple_port(sin_, "in", SND_SEQ_PORT_CAP_WRITE | SND_SEQ_PORT_CAP_SUBS_WRITE, SND_SEQ_PORT_TYPE_APPLICATION);
    int ann = snd_seq_create_simple_port(sin_, "news", SND_SEQ_PORT_CAP_WRITE | SND_SEQ_PORT_CAP_SUBS_WRITE | SND_SEQ_PORT_CAP_NO_EXPORT, SND_SEQ_PORT_TYPE_APPLICATION); snd_seq_connect_from(sin_, ann, SND_SEQ_CLIENT_SYSTEM, SND_SEQ_PORT_SYSTEM_ANNOUNCE);
    in_queue = snd_seq_alloc_queue(sin_); snd_seq_start_queue(sin_, in_queue, nullptr); snd_seq_drain_output(sin_);

    ableton::Link link(my_tempo); lnk = &link; link.enableStartStopSync(true); link.enable(net_sync);
    std::thread clk(clock_loop); scan(); long long next_scan = mono_us() + 2000000, next_push = 0, next_save = 0; bool rescan = false; long long rescan_at = 0;
    std::map<int, std::string> apps;
    while (!quit) {
        std::vector<pollfd> p{{ls, POLLIN, 0}}; for (auto &x : apps) p.push_back({x.first, POLLIN, 0}); size_t ns = p.size(); int n = snd_seq_poll_descriptors_count(sin_, POLLIN); p.resize(ns + n); snd_seq_poll_descriptors(sin_, &p[ns], n, POLLIN);
        poll(p.data(), p.size(), apps.empty() ? 200 : 40); long long now = mono_us();
        snd_seq_event_t *e; while (snd_seq_event_input(sin_, &e) >= 0 && e) { if (e->source.client == SND_SEQ_CLIENT_SYSTEM) { rescan = true; rescan_at = now + 250000; } on_event(e); }
        if (p[0].revents & POLLIN) { int c = accept4(ls, nullptr, nullptr, SOCK_CLOEXEC | SOCK_NONBLOCK); if (c >= 0) apps[c] = ""; }
        for (size_t i = 1; i < ns; i++) if (p[i].revents) {
            int fd = p[i].fd; char b[4096]; ssize_t r = read(fd, b, sizeof b); if (r == 0 || (r < 0 && errno != EAGAIN)) { release(fd); close(fd); apps.erase(fd); continue; } if (r < 0) continue;
            std::string &buf = apps[fd]; buf.append(b, r); size_t nl; if (buf.size() > 65536) buf.clear();
            while ((nl = buf.find('\n')) != std::string::npos) { json c = json::parse(buf.substr(0, nl), nullptr, false); buf.erase(0, nl + 1); if (c.is_object()) try { command(fd, c); } catch (const std::exception &x) { fprintf(stderr, "command: %s\n", x.what()); } next_push = 0; }
        }
        if ((rescan && now > rescan_at) || now > next_scan) { rescan = false; next_scan = now + 2000000; scan(); }
        stay_awake(mode == PLAYING);
        if (lead) { auto st = link.captureAppSessionState(); if (std::fabs(st.tempo() - my_tempo) > .005) { st.setTempo(my_tempo, link.clock().micros()); link.commitAppSessionState(st); } }
        else { double t = link.captureAppSessionState().tempo(); if (std::fabs(t - my_tempo) > .005) { my_tempo = t; dirty = true; } }
        if (!apps.empty() && now >= next_push) { next_push = now + 80000; std::string s = state().dump(-1, ' ', false, json::error_handler_t::replace) + "\n"; for (auto &x : apps) (void)!::send(x.first, s.data(), s.size(), MSG_NOSIGNAL | MSG_DONTWAIT); }
        if (dirty && now > next_save) { std::lock_guard<std::mutex> g(M); save(); next_save = now + 1000000; }
    }
    if (mode == PLAYING) stop(); stay_awake(false); clk.join(); { std::lock_guard<std::mutex> g(M); if (dirty) save(); } unlink(a.sun_path); return 0;
}
