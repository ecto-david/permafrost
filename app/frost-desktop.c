/* Permafrost desktop: background picture and icons, plus the picture picker (--background).
   Icons are whatever is in ~/Desktop. Links to installed apps start the app; anything else opens in its usual app. */
#include <gdk/gdkkeysyms.h>
#include <gio/gdesktopappinfo.h>
#include <glib/gstdio.h>
#include <gtk-layer-shell.h>
#include <gtk/gtk.h>
#include <stdbool.h>
#include <stdlib.h>

enum { CW = 112, CH = 108, PADX = 10, PADY = 12, ICON = 48 };
typedef struct { char *path, *file, *label; GAppInfo *app; cairo_surface_t *icon; int col, row; } Item;

static GtkWidget *win, *area; static GPtrArray *items; static char *deskdir, *confdir, *layoutfile;
static cairo_surface_t *wall; static int wall_w, wall_h; static char *wallfile;
static Item *sel, *drag; static double px, py, dx, dy; static bool moved, held; static guint reload_id;

static char *conf(const char *n) { return g_build_filename(confdir, n, NULL); }
static void item_free(gpointer p) { Item *i = p; g_free(i->path); g_free(i->file); g_free(i->label); g_clear_object(&i->app); if (i->icon) cairo_surface_destroy(i->icon); g_free(i); }
static void run(const char *cmd) { GError *e = NULL; if (!g_spawn_command_line_async(cmd, &e)) { g_warning("%s", e->message); g_error_free(e); } }

/* ---------- pictures ---------- */
static GdkPixbuf *load_picture(const char *path, int max, GError **e) {
    int w = 0, h = 0; gdk_pixbuf_get_file_info(path, &w, &h);
    GdkPixbuf *p = (w > max || h > max) ? gdk_pixbuf_new_from_file_at_size(path, max, max, e) : gdk_pixbuf_new_from_file(path, e);
    if (!p) return NULL;
    GdkPixbuf *o = gdk_pixbuf_apply_embedded_orientation(p); g_object_unref(p); return o;
}
/* Keep our own screen-sized copy, so big photos stay quick and moving the original changes nothing */
static bool set_picture(const char *src, const char *name, GError **e) {
    GdkPixbuf *p = load_picture(src, 2560, e); if (!p) return false;
    if (gdk_pixbuf_get_has_alpha(p)) { GdkPixbuf *q = gdk_pixbuf_composite_color_simple(p, gdk_pixbuf_get_width(p), gdk_pixbuf_get_height(p), GDK_INTERP_NEAREST, 255, 64, 0x0c141c, 0x0c141c); g_object_unref(p); p = q; }
    g_mkdir_with_parents(confdir, 0700);
    char *tmp = g_strdup_printf("%s/.%s.new", confdir, name), *dst = conf(name);
    bool ok = gdk_pixbuf_save(p, tmp, "jpeg", e, "quality", "92", NULL) && g_rename(tmp, dst) == 0;
    g_object_unref(p); g_free(tmp); g_free(dst); return ok;
}
static void drop_picture(const char *name) { char *f = conf(name); g_unlink(f); g_free(f); }

/* ---------- desktop ---------- */
static void wall_make(int w, int h, int s) {
    if (wall) { cairo_surface_destroy(wall); wall = NULL; }
    wall_w = w; wall_h = h; GdkPixbuf *p = load_picture(wallfile, 2560, NULL); if (!p) return;
    double W = w * s, H = h * s, iw = gdk_pixbuf_get_width(p), ih = gdk_pixbuf_get_height(p), k = MAX(W / iw, H / ih);
    wall = gdk_window_create_similar_image_surface(gtk_widget_get_window(area), CAIRO_FORMAT_RGB24, W, H, s);
    cairo_t *c = cairo_create(wall); cairo_scale(c, 1.0 / s, 1.0 / s); cairo_translate(c, (W - iw * k) / 2, (H - ih * k) / 2); cairo_scale(c, k, k);
    gdk_cairo_set_source_pixbuf(c, p, 0, 0); cairo_paint(c); cairo_destroy(c); g_object_unref(p);
}
static void cell_xy(const Item *i, double *x, double *y) { *x = PADX + i->col * CW; *y = PADY + i->row * CH; if (i == drag && moved) { *x = px - dx; *y = py - dy; } }
static void item_draw(cairo_t *c, Item *i) {
    double x, y; cell_xy(i, &x, &y);
    if (i == sel) { cairo_set_source_rgba(c, .56, .86, .94, .22); cairo_rectangle(c, x + 3, y, CW - 6, CH - 4); cairo_fill(c); }
    if (i->icon) { cairo_set_source_surface(c, i->icon, x + (CW - ICON) / 2., y + 8); cairo_paint(c); }
    PangoLayout *l = gtk_widget_create_pango_layout(area, i->label); PangoFontDescription *f = pango_font_description_from_string("Inter 10.5");
    pango_layout_set_font_description(l, f); pango_layout_set_width(l, (CW - 10) * PANGO_SCALE); pango_layout_set_alignment(l, PANGO_ALIGN_CENTER);
    pango_layout_set_wrap(l, PANGO_WRAP_WORD_CHAR); pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END); pango_layout_set_height(l, -2);
    for (int k = 0; k < 2; k++) { cairo_move_to(c, x + 5 + !k, y + 62 + !k); cairo_set_source_rgba(c, k ? .95 : 0, k ? .97 : 0, k ? 1 : 0, k ? 1 : .75); pango_cairo_show_layout(c, l); }
    pango_font_description_free(f); g_object_unref(l);
}
static gboolean on_draw(GtkWidget *w, cairo_t *c, gpointer u) {
    (void)u; int W = gtk_widget_get_allocated_width(w), H = gtk_widget_get_allocated_height(w);
    if (W != wall_w || H != wall_h) wall_make(W, H, gtk_widget_get_scale_factor(w));
    if (wall) cairo_set_source_surface(c, wall, 0, 0); else cairo_set_source_rgb(c, .047, .078, .11);
    cairo_paint(c);
    for (guint n = 0; n < items->len; n++) if (items->pdata[n] != drag) item_draw(c, items->pdata[n]);
    if (drag) item_draw(c, drag);
    return TRUE;
}
static Item *at_cell(int col, int row, const Item *not) { for (guint n = 0; n < items->len; n++) { Item *i = items->pdata[n]; if (i != not && i->col == col && i->row == row) return i; } return NULL; }
static Item *at_xy(double x, double y) { return x < PADX || y < PADY ? NULL : at_cell((x - PADX) / CW, (y - PADY) / CH, NULL); }
static void grid(int *cols, int *rows) { *cols = MAX(1, (gtk_widget_get_allocated_width(area) - PADX) / CW); *rows = MAX(1, (gtk_widget_get_allocated_height(area) - PADY) / CH); }

static void layout(bool tidy) {
    int cols, rows; bool fresh = false; grid(&cols, &rows); GKeyFile *k = g_key_file_new(); if (!tidy) g_key_file_load_from_file(k, layoutfile, 0, NULL);
    for (guint n = 0; n < items->len; n++) ((Item *)items->pdata[n])->col = -1;
    for (guint n = 0; n < items->len; n++) { Item *i = items->pdata[n]; gsize len = 0; int *v = g_key_file_get_integer_list(k, "icons", i->file, &len, NULL);
        if (v && len == 2 && v[0] >= 0 && v[0] < cols && v[1] >= 0 && v[1] < rows && !at_cell(v[0], v[1], i)) { i->col = v[0]; i->row = v[1]; } g_free(v); }
    for (guint n = 0; n < items->len; n++) { Item *i = items->pdata[n]; if (i->col >= 0) continue;
        for (int s = 0;; s++) if (!at_cell(s / rows, s % rows, i)) { i->col = s / rows; i->row = s % rows; break; }
        /* remember a new icon's spot, so adding or removing apps never moves the others */
        if (gtk_widget_get_allocated_width(area) > 200 && !g_key_file_has_key(k, "icons", i->file, NULL)) { int v[2] = {i->col, i->row}; g_key_file_set_integer_list(k, "icons", i->file, v, 2); fresh = true; } }
    if (fresh && !tidy) g_key_file_save_to_file(k, layoutfile, NULL);
    g_key_file_free(k); gtk_widget_queue_draw(area);
}
static void layout_save(void) {
    GKeyFile *k = g_key_file_new(); for (guint n = 0; n < items->len; n++) { Item *i = items->pdata[n]; int v[2] = {i->col, i->row}; g_key_file_set_integer_list(k, "icons", i->file, v, 2); }
    g_mkdir_with_parents(confdir, 0700); g_key_file_save_to_file(k, layoutfile, NULL); g_key_file_free(k);
}
/* Only entries that live where apps are installed can start programs; a stray .desktop file is just a file */
static GAppInfo *as_app(const char *path) {
    char *r = realpath(path, NULL); if (!r) return NULL; GAppInfo *a = NULL; char *own = g_build_filename(g_get_user_data_dir(), "applications/", NULL);
    if (g_str_has_suffix(r, ".desktop") && (g_str_has_prefix(r, "/usr/share/applications/") || g_str_has_prefix(r, "/usr/local/share/applications/") || g_str_has_prefix(r, own))) {
        char *id = g_path_get_basename(r); a = (GAppInfo *)g_desktop_app_info_new(id); g_free(id); }
    g_free(own); free(r); return a;
}
static int by_name(gconstpointer a, gconstpointer b) { const Item *x = *(Item *const *)a, *y = *(Item *const *)b; if (!x->app != !y->app) return x->app ? -1 : 1; return g_utf8_collate(x->label, y->label); }
static gboolean reload(gpointer u) {
    (void)u; reload_id = 0; sel = drag = NULL; g_ptr_array_set_size(items, 0);
    GDir *d = g_dir_open(deskdir, 0, NULL); const char *n; int s = gtk_widget_get_scale_factor(area); GtkIconTheme *th = gtk_icon_theme_get_default();
    while (d && (n = g_dir_read_name(d))) { if (*n == '.') continue;
        char *path = g_build_filename(deskdir, n, NULL); GFile *f = g_file_new_for_path(path); GFileInfo *fi = g_file_query_info(f, "standard::icon,standard::display-name", 0, NULL, NULL); g_object_unref(f);
        if (!fi) { g_free(path); continue; }
        Item *i = g_new0(Item, 1); i->path = path; i->file = g_strdup(n); i->app = as_app(path);
        i->label = g_strdup(i->app ? g_app_info_get_display_name(i->app) : g_file_info_get_display_name(fi));
        GIcon *ic = i->app ? g_app_info_get_icon(i->app) : g_file_info_get_icon(fi);
        GtkIconInfo *ii = ic ? gtk_icon_theme_lookup_by_gicon_for_scale(th, ic, ICON, s, GTK_ICON_LOOKUP_FORCE_SIZE) : NULL;
        if (!ii) ii = gtk_icon_theme_lookup_icon_for_scale(th, i->app ? "application-x-executable" : "text-x-generic", ICON, s, GTK_ICON_LOOKUP_FORCE_SIZE);
        if (ii) { i->icon = gtk_icon_info_load_surface(ii, gtk_widget_get_window(area), NULL); g_object_unref(ii); }
        g_object_unref(fi); g_ptr_array_add(items, i); }
    if (d) g_dir_close(d);
    g_ptr_array_sort(items, by_name); layout(false); return G_SOURCE_REMOVE;
}
static void files_changed(void) { if (reload_id) g_source_remove(reload_id); reload_id = g_timeout_add(200, reload, NULL); }
static void conf_changed(GFileMonitor *m, GFile *f, GFile *o, GFileMonitorEvent e, gpointer u) {
    (void)m; (void)e; (void)u; char *a = g_file_get_basename(f), *b = o ? g_file_get_basename(o) : NULL;
    if (!g_strcmp0(a, "desktop.jpg") || !g_strcmp0(b, "desktop.jpg")) { wall_w = 0; gtk_widget_queue_draw(area); } g_free(a); g_free(b);
}
static gboolean cursor_back(gpointer u) { (void)u; gdk_window_set_cursor(gtk_widget_get_window(win), NULL); return G_SOURCE_REMOVE; }
static void open_item(Item *i) {
    GdkDisplay *d = gdk_display_get_default(); GAppLaunchContext *c = G_APP_LAUNCH_CONTEXT(gdk_display_get_app_launch_context(d)); GError *e = NULL; bool ok;
    if (i->app) ok = g_app_info_launch(i->app, NULL, c, &e); else { char *u = g_filename_to_uri(i->path, NULL, NULL); ok = g_app_info_launch_default_for_uri(u, c, &e); g_free(u); }
    g_object_unref(c); if (!ok) { g_warning("%s", e ? e->message : "could not open"); g_clear_error(&e); return; }
    GdkCursor *cu = gdk_cursor_new_from_name(d, "progress"); gdk_window_set_cursor(gtk_widget_get_window(win), cu); if (cu) g_object_unref(cu); g_timeout_add(2500, cursor_back, NULL);
}
/* menus */
static void m_open(GtkWidget *w, gpointer u) { (void)w; (void)u; if (sel) open_item(sel); }
static void m_remove(GtkWidget *w, gpointer u) { (void)w; (void)u; if (!sel) return; if (sel->app) g_unlink(sel->path); else { GFile *f = g_file_new_for_path(sel->path); GError *e = NULL; if (!g_file_trash(f, NULL, &e)) { g_warning("%s", e->message); g_error_free(e); } g_object_unref(f); } }
static void m_run(GtkWidget *w, gpointer cmd) { (void)w; run(cmd); }
static void m_files(GtkWidget *w, gpointer u) { (void)w; (void)u; char *q = g_shell_quote(deskdir), *c = g_strconcat("pcmanfm ", q, NULL); run(c); g_free(q); g_free(c); }
static void m_folder(GtkWidget *w, gpointer u) { (void)w; (void)u; for (int n = 1; n < 100; n++) { char *b = n == 1 ? g_strdup("New folder") : g_strdup_printf("New folder %d", n), *p = g_build_filename(deskdir, b, NULL); int r = g_mkdir(p, 0755); g_free(b); g_free(p); if (r == 0) break; } }
static void m_tidy(GtkWidget *w, gpointer u) { (void)w; (void)u; layout(true); layout_save(); }
static void m_add(GtkWidget *w, gpointer id) {
    (void)w; GDesktopAppInfo *a = g_desktop_app_info_new(id); if (!a) return;
    char *l = g_build_filename(deskdir, id, NULL); GFile *f = g_file_new_for_path(l); g_file_make_symbolic_link(f, g_desktop_app_info_get_filename(a), NULL, NULL); g_object_unref(f); g_free(l); g_object_unref(a);
}
static GtkWidget *add(GtkWidget *m, const char *t, GCallback f, gpointer u) { GtkWidget *i = gtk_menu_item_new_with_label(t); if (f) g_signal_connect(i, "activate", f, u); gtk_menu_shell_append(GTK_MENU_SHELL(m), i); return i; }
static int app_cmp(gconstpointer a, gconstpointer b) { return g_utf8_collate(g_app_info_get_display_name((GAppInfo *)a), g_app_info_get_display_name((GAppInfo *)b)); }
static void menu(Item *i, GdkEvent *e) {
    static GtkWidget *m; if (m) gtk_widget_destroy(m); m = gtk_menu_new(); sel = i; gtk_widget_queue_draw(area);
    if (i) { add(m, "Open", G_CALLBACK(m_open), NULL); add(m, i->app ? "Remove from desktop" : "Move to trash", G_CALLBACK(m_remove), NULL); }
    else {
        GtkWidget *s = gtk_menu_new(); gtk_menu_item_set_submenu(GTK_MENU_ITEM(add(m, "Add app", NULL, NULL)), s); GList *l = g_list_sort(g_app_info_get_all(), app_cmp); int c = 0;
        for (GList *n = l; n; n = n->next) { const char *id = g_app_info_get_id(n->data); if (!id || !g_app_info_should_show(n->data)) continue; bool have = false; for (guint k = 0; k < items->len; k++) have |= ((Item *)items->pdata[k])->app && !g_strcmp0(g_app_info_get_id(((Item *)items->pdata[k])->app), id);
            if (have) continue;
            GtkWidget *w = add(s, g_app_info_get_display_name(n->data), NULL, NULL); g_signal_connect_data(w, "activate", G_CALLBACK(m_add), g_strdup(id), (GClosureNotify)(void (*)(void))g_free, 0); c++; }
        if (!c) gtk_widget_set_sensitive(add(s, "All apps are here already", NULL, NULL), FALSE);
        g_list_free_full(l, g_object_unref);
        add(m, "New folder", G_CALLBACK(m_folder), NULL); add(m, "Open desktop folder", G_CALLBACK(m_files), NULL); gtk_menu_shell_append(GTK_MENU_SHELL(m), gtk_separator_menu_item_new());
        add(m, "Change background", G_CALLBACK(m_run), "frost-desktop --background"); add(m, "Line up icons", G_CALLBACK(m_tidy), NULL); add(m, "Rotate screen", G_CALLBACK(m_run), "/usr/lib/permafrost/rotate next");
    }
    gtk_widget_show_all(m);
    GdkRectangle r = {e->button.x, e->button.y, 1, 1}; gtk_menu_popup_at_rect(GTK_MENU(m), gtk_widget_get_window(area), &r, GDK_GRAVITY_SOUTH_EAST, GDK_GRAVITY_NORTH_WEST, e);
}
static bool is_touch(GdkEvent *e) { GdkDevice *d = gdk_event_get_source_device(e); return d && gdk_device_get_source(d) == GDK_SOURCE_TOUCHSCREEN; }
static gboolean on_press(GtkWidget *w, GdkEventButton *e, gpointer u) {
    (void)w; (void)u; px = e->x; py = e->y; Item *i = at_xy(px, py);
    if (e->type == GDK_2BUTTON_PRESS && e->button == 1) { if (i && !is_touch((GdkEvent *)e)) { drag = NULL; open_item(i); } return TRUE; }
    if (e->type != GDK_BUTTON_PRESS) return TRUE;
    held = moved = false; if (e->button == 3) { drag = NULL; menu(i, (GdkEvent *)e); return TRUE; }
    sel = i; drag = e->button == 1 ? i : NULL; if (i) { dx = px - (PADX + i->col * CW); dy = py - (PADY + i->row * CH); } gtk_widget_queue_draw(area); return TRUE;
}
static gboolean on_motion(GtkWidget *w, GdkEventMotion *e, gpointer u) {
    (void)w; (void)u; static double sx, sy; if (!drag || held) return TRUE; if (!moved) { sx = dx + PADX + drag->col * CW; sy = dy + PADY + drag->row * CH; if (ABS(e->x - sx) + ABS(e->y - sy) < 14) return TRUE; moved = true; }
    px = e->x; py = e->y; gtk_widget_queue_draw(area); return TRUE;
}
static gboolean on_release(GtkWidget *w, GdkEventButton *e, gpointer u) {
    (void)w; (void)u; Item *i = drag; drag = NULL;
    if (held) { held = moved = false; menu(sel, (GdkEvent *)e); return TRUE; } /* the menu can only open once the finger lifts */
    if (!i) return TRUE;
    if (moved) { int cols, rows; grid(&cols, &rows); int c = CLAMP((int)((e->x - PADX) / CW), 0, cols - 1), r = CLAMP((int)((e->y - PADY) / CH), 0, rows - 1); Item *o = at_cell(c, r, i); if (o) { o->col = i->col; o->row = i->row; } i->col = c; i->row = r; layout_save(); }
    else if (is_touch((GdkEvent *)e)) { open_item(i); sel = NULL; }
    moved = false; gtk_widget_queue_draw(area); return TRUE;
}
static void on_hold(GtkGestureLongPress *g, double x, double y, gpointer u) { (void)g; (void)u; if (moved) return; held = true; drag = NULL; sel = at_xy(x, y); gtk_widget_queue_draw(area); }
static void on_size(GtkWidget *w, GdkRectangle *r, gpointer u) { (void)w; (void)u; static int W, H; if (r->width != W || r->height != H) { W = r->width; H = r->height; layout(false); } }

static int desktop(void) {
    GtkCssProvider *css = gtk_css_provider_new(); /* finger-sized menus, same look as the taskbar's */
    gtk_css_provider_load_from_data(css, "menu{background:#15212c;color:#e8f2f7;border:1px solid #3b5a70;font-family:Inter;font-size:15px}menuitem{padding:11px 20px}menuitem:hover{background:#223747}menu separator{background:#3b5a70;margin:2px 0}", -1, NULL);
    gtk_style_context_add_provider_for_screen(gdk_screen_get_default(), GTK_STYLE_PROVIDER(css), GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    items = g_ptr_array_new_with_free_func(item_free); g_mkdir_with_parents(deskdir, 0755); g_mkdir_with_parents(confdir, 0700); wallfile = conf("desktop.jpg"); layoutfile = conf("desktop-icons");
    win = gtk_window_new(GTK_WINDOW_TOPLEVEL); gtk_layer_init_for_window(GTK_WINDOW(win)); gtk_layer_set_namespace(GTK_WINDOW(win), "desktop"); gtk_layer_set_layer(GTK_WINDOW(win), GTK_LAYER_SHELL_LAYER_BACKGROUND);
    for (int e = 0; e < GTK_LAYER_SHELL_EDGE_ENTRY_NUMBER; e++) gtk_layer_set_anchor(GTK_WINDOW(win), e, TRUE);
    area = gtk_drawing_area_new(); gtk_container_add(GTK_CONTAINER(win), area);
    gtk_widget_add_events(area, GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK | GDK_BUTTON_MOTION_MASK);
    g_signal_connect(area, "draw", G_CALLBACK(on_draw), NULL); g_signal_connect(area, "button-press-event", G_CALLBACK(on_press), NULL); g_signal_connect(area, "button-release-event", G_CALLBACK(on_release), NULL);
    g_signal_connect(area, "motion-notify-event", G_CALLBACK(on_motion), NULL); g_signal_connect(area, "size-allocate", G_CALLBACK(on_size), NULL);
    GtkGesture *lp = gtk_gesture_long_press_new(area); gtk_gesture_single_set_touch_only(GTK_GESTURE_SINGLE(lp), TRUE); gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(lp), GTK_PHASE_CAPTURE); g_signal_connect(lp, "pressed", G_CALLBACK(on_hold), NULL);
    gtk_widget_show_all(win); reload(NULL);
    GFile *a = g_file_new_for_path(deskdir), *b = g_file_new_for_path(confdir);
    GFileMonitor *ma = g_file_monitor_directory(a, 0, NULL, NULL), *mb = g_file_monitor_directory(b, G_FILE_MONITOR_WATCH_MOVES, NULL, NULL);
    if (ma) g_signal_connect(ma, "changed", G_CALLBACK(files_changed), NULL);
    if (mb) g_signal_connect(mb, "changed", G_CALLBACK(conf_changed), NULL);
    g_signal_connect(g_app_info_monitor_get(), "changed", G_CALLBACK(files_changed), NULL);
    gtk_main(); return 0;
}

/* ---------- picture picker ---------- */
static GtkWidget *chooser, *status, *preview;
static void use(GtkWidget *w, gpointer what) {
    (void)w; char *f = gtk_file_chooser_get_filename(GTK_FILE_CHOOSER(chooser)); GError *e = NULL; const char *n = what;
    if (!f || g_file_test(f, G_FILE_TEST_IS_DIR)) { gtk_label_set_text(GTK_LABEL(status), "Choose a picture first."); g_free(f); return; }
    bool ok = (*n == 'l' || set_picture(f, "desktop.jpg", &e)) && (*n == 'd' || set_picture(f, "lock.jpg", &e));
    gtk_label_set_text(GTK_LABEL(status), ok ? (*n == 'd' ? "Desktop background changed." : *n == 'l' ? "Lock screen background changed." : "Desktop and lock screen backgrounds changed.") : e ? e->message : "That picture could not be used."); g_clear_error(&e); g_free(f);
}
static void plain(GtkWidget *w, gpointer u) { (void)w; (void)u; drop_picture("desktop.jpg"); drop_picture("lock.jpg"); gtk_label_set_text(GTK_LABEL(status), "Back to the plain background."); }
static void show_preview(GtkFileChooser *c, gpointer u) {
    (void)u; char *f = gtk_file_chooser_get_preview_filename(c); GdkPixbuf *p = f && g_file_test(f, G_FILE_TEST_IS_REGULAR) ? load_picture(f, 300, NULL) : NULL;
    gtk_image_set_from_pixbuf(GTK_IMAGE(preview), p); gtk_file_chooser_set_preview_widget_active(c, p != NULL); if (p) g_object_unref(p); g_free(f);
}
static int picker(const char *file) {
    GtkWidget *w = gtk_window_new(GTK_WINDOW_TOPLEVEL), *v = gtk_box_new(GTK_ORIENTATION_VERTICAL, 8), *b = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    gtk_window_set_title(GTK_WINDOW(w), "Background"); gtk_window_set_default_size(GTK_WINDOW(w), 960, 560); g_signal_connect(w, "destroy", gtk_main_quit, NULL);
    chooser = gtk_file_chooser_widget_new(GTK_FILE_CHOOSER_ACTION_OPEN); GtkFileFilter *f = gtk_file_filter_new(); gtk_file_filter_add_pixbuf_formats(f); gtk_file_filter_set_name(f, "Pictures"); gtk_file_chooser_add_filter(GTK_FILE_CHOOSER(chooser), f);
    preview = gtk_image_new(); gtk_file_chooser_set_preview_widget(GTK_FILE_CHOOSER(chooser), preview); gtk_file_chooser_set_use_preview_label(GTK_FILE_CHOOSER(chooser), FALSE); g_signal_connect(chooser, "update-preview", G_CALLBACK(show_preview), NULL);
    if (file) { char *abs = g_canonicalize_filename(file, NULL); gtk_file_chooser_set_filename(GTK_FILE_CHOOSER(chooser), abs); g_free(abs); }
    else { char *p = g_build_filename(g_get_home_dir(), "Pictures", NULL); gtk_file_chooser_set_current_folder(GTK_FILE_CHOOSER(chooser), p); g_free(p); }
    status = gtk_label_new("Choose a picture, then where to use it."); gtk_label_set_xalign(GTK_LABEL(status), 0); gtk_label_set_ellipsize(GTK_LABEL(status), PANGO_ELLIPSIZE_END);
    struct { const char *t; GCallback f; char *u; } bs[] = {{"Plain", G_CALLBACK(plain), NULL}, {"Lock screen", G_CALLBACK(use), "l"}, {"Desktop", G_CALLBACK(use), "d"}, {"Both", G_CALLBACK(use), "b"}};
    gtk_box_pack_start(GTK_BOX(b), status, TRUE, TRUE, 4);
    for (int i = 0; i < 4; i++) { GtkWidget *k = gtk_button_new_with_label(bs[i].t); gtk_widget_set_size_request(k, 110, 44); g_signal_connect(k, "clicked", bs[i].f, bs[i].u); gtk_box_pack_start(GTK_BOX(b), k, FALSE, FALSE, 0); }
    gtk_container_set_border_width(GTK_CONTAINER(v), 8); gtk_box_pack_start(GTK_BOX(v), chooser, TRUE, TRUE, 0); gtk_box_pack_start(GTK_BOX(v), b, FALSE, FALSE, 0); gtk_container_add(GTK_CONTAINER(w), v);
    gtk_widget_show_all(w); gtk_main(); return 0;
}
int main(int argc, char **argv) {
    g_set_prgname("frost-desktop"); confdir = g_build_filename(g_get_user_config_dir(), "permafrost", NULL); deskdir = g_build_filename(g_get_home_dir(), "Desktop", NULL);
    if (argc == 4 && !strcmp(argv[1], "--set")) { GError *e = NULL; const char *n = argv[2]; if ((*n == 'l' || set_picture(argv[3], "desktop.jpg", &e)) && (*n == 'd' || set_picture(argv[3], "lock.jpg", &e))) return 0; fprintf(stderr, "%s\n", e ? e->message : "failed"); return 1; }
    gtk_init(&argc, &argv);
    return argc > 1 && !strcmp(argv[1], "--background") ? picker(argc > 2 ? argv[2] : NULL) : desktop();
}
