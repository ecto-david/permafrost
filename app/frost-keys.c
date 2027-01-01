/* On-screen keys for the lock screen (a gtklock module), so the tablet can be unlocked without its keyboard cover. */
#include <gtk/gtk.h>
#include "window.h"
#include "gtklock.h"
G_MODULE_EXPORT const guint module_major_version = 4, module_minor_version = 0;
static const char *rows[2][4] = {{"1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"}, {"!@#$%^&*()", "-_=+[]{}\\|", ";:'\"~`<>", ",./?"}};
typedef struct { struct Window *w; GtkWidget *keys, *btn[40]; int n, shift, sym; } Keys;
static void put(Keys *k, const char *s) {
    GtkEditable *e = GTK_EDITABLE(k->w->input_field); gtk_editable_delete_selection(e); int p = gtk_editable_get_position(e); gtk_editable_insert_text(e, s, -1, &p); gtk_editable_set_position(e, p);
}
static void labels(Keys *k) {
    int n = 0; for (int r = 0; r < 4; r++) { int len = strlen(rows[0][r]), sl = strlen(rows[1][r]); for (int c = 0; c < len; c++, n++) {
        char t[2] = {k->sym ? (c < sl ? rows[1][r][c] : 0) : rows[0][r][c], 0}; if (k->shift && !k->sym) t[0] = g_ascii_toupper(t[0]); gtk_button_set_label(GTK_BUTTON(k->btn[n]), t); gtk_widget_set_sensitive(k->btn[n], t[0] != 0); } }
}
static void letter(GtkButton *b, Keys *k) { put(k, gtk_button_get_label(b)); if (k->shift) { k->shift = 0; labels(k); } }
static void space(GtkButton *b, Keys *k) { (void)b; put(k, " "); }
static void shift(GtkButton *b, Keys *k) { (void)b; k->shift ^= 1; labels(k); }
static void sym(GtkButton *b, Keys *k) { k->sym ^= 1; gtk_button_set_label(b, k->sym ? "abc" : "#+="); labels(k); }
static void back(GtkButton *b, Keys *k) { (void)b; g_signal_emit_by_name(k->w->input_field, "backspace"); }
static void enter(GtkButton *b, Keys *k) { (void)b; gtk_widget_activate(k->w->input_field); }
static void toggle(GtkButton *b, Keys *k) { (void)b; gtk_widget_set_visible(k->keys, !gtk_widget_get_visible(k->keys)); }
static GtkWidget *key(Keys *k, GtkWidget *box, const char *t, int w, GCallback f) {
    GtkWidget *b = gtk_button_new_with_label(t); gtk_widget_set_name(b, "frost-key"); gtk_widget_set_can_focus(b, FALSE); gtk_widget_set_size_request(b, w, 50); g_signal_connect(b, "clicked", f, k); gtk_box_pack_start(GTK_BOX(box), b, FALSE, FALSE, 0); return b;
}
G_MODULE_EXPORT void on_window_create(struct GtkLock *g, struct Window *w) {
    (void)g; Keys *k = g_new0(Keys, 1); k->w = w; k->keys = gtk_box_new(GTK_ORIENTATION_VERTICAL, 5); GtkWidget *b[5];
    for (int r = 0; r < 5; r++) { b[r] = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 5); gtk_widget_set_halign(b[r], GTK_ALIGN_CENTER); gtk_box_pack_start(GTK_BOX(k->keys), b[r], FALSE, FALSE, 0); }
    for (int r = 0; r < 4; r++) { if (r == 3) key(k, b[r], "Shift", 82, G_CALLBACK(shift)); for (size_t c = 0; c < strlen(rows[0][r]); c++) k->btn[k->n++] = key(k, b[r], "", 58, G_CALLBACK(letter)); if (r == 3) key(k, b[r], "Delete", 82, G_CALLBACK(back)); }
    key(k, b[4], "#+=", 82, G_CALLBACK(sym)); key(k, b[4], "Space", 330, G_CALLBACK(space)); key(k, b[4], "Unlock", 145, G_CALLBACK(enter)); labels(k);
    GtkWidget *t = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0); gtk_widget_set_halign(t, GTK_ALIGN_CENTER); key(k, t, "Show or hide keys", 170, G_CALLBACK(toggle));
    gtk_widget_show_all(t); gtk_widget_show_all(k->keys); gtk_widget_set_no_show_all(k->keys, TRUE); gtk_widget_hide(k->keys);
    gtk_box_pack_end(GTK_BOX(w->window_box), t, FALSE, FALSE, 0); gtk_box_pack_end(GTK_BOX(w->window_box), k->keys, FALSE, FALSE, 0); g_object_set_data_full(G_OBJECT(w->window), "frost-keys", k, g_free);
}
