from datetime import datetime
from zoneinfo import ZoneInfo

import requests
import streamlit as st
from supabase import create_client

# ================= CONFIGURACIÓN DE LA PÁGINA =================
st.set_page_config(
    page_title="MyHome Command Center",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CATEGORIAS = ["Suhaila", "Casa", "General"]
FORMATO_DT = "%Y-%m-%d %H:%M"
TZ = ZoneInfo("Europe/Madrid")


# ================= CONEXIÓN (una sola vez, claves en secrets) =================
@st.cache_resource
def get_supabase():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


supabase = get_supabase()


# ================= DATOS (una sola consulta, cacheada) =================
@st.cache_data(ttl=30, show_spinner=False)
def cargar_tareas():
    res = supabase.table("tasks").select("*").order("datetime").execute()
    return res.data or []


def refrescar():
    cargar_tareas.clear()
    st.rerun()


def parsear_dt(texto):
    try:
        return datetime.strptime(texto, FORMATO_DT)
    except (TypeError, ValueError):
        return datetime.now(TZ).replace(tzinfo=None)


# ================= ESTILOS =================
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;800&family=Inter:wght@300;400;600&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; color: #e2e8f0; }
    .stApp { background-color: #0b0f19; }
    h1, h2, h3, .brand-title { font-family: 'Orbitron', sans-serif; letter-spacing: 1px; }
    .stButton>button {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        color: #38bdf8; border: 1px solid #38bdf8;
        font-family: 'Orbitron', sans-serif; border-radius: 8px;
        transition: all 0.3s ease;
    }
    .stButton>button:hover {
        background: #38bdf8; color: #0f172a;
        box-shadow: 0 0 15px rgba(56, 189, 248, 0.5);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ================= HORA LOCAL =================
ahora = datetime.now(TZ)
hoy_str = ahora.strftime("%Y-%m-%d")
ahora_naive = ahora.replace(tzinfo=None)


# ================= AVISO TELEGRAM (CallMeBot) =================
def enviar_aviso_callmebot(mensaje):
    try:
        r = requests.get(
            "https://api.callmebot.com/text.php",
            params={
                "user": st.secrets["CALLMEBOT_USER"],
                "text": mensaje,
                "apikey": st.secrets["CALLMEBOT_KEY"],
            },
            timeout=10,
        )
        return (True, "OK") if r.status_code == 200 else (False, f"HTTP {r.status_code}: {r.text}")
    except requests.RequestException as e:
        return False, str(e)


# ================= CABECERA =================
st.markdown(
    "<h1 style='text-align:center;color:#38bdf8;'>🏠 MYHOME COMMAND CENTER</h1>",
    unsafe_allow_html=True,
)
st.markdown(
    f"<p style='text-align:center;color:#94a3b8;'>Hora local: {ahora:%d/%m/%Y %H:%M}</p>",
    unsafe_allow_html=True,
)
st.markdown("---")

try:
    tareas = cargar_tareas()
except Exception as e:
    st.error(f"No se pudo conectar con la base de datos: {e}")
    st.stop()

hoy = [
    t for t in tareas
    if t.get("category") in ("Suhaila", "Casa")
    and (t.get("datetime") or "").startswith(hoy_str)
    and t.get("status") != "done"
]
if hoy:
    st.warning(f"🚨 **Aviso diario:** tienes {len(hoy)} tarea(s) para hoy en Suhaila o Casa.")


# ================= SECCIÓN POR CATEGORÍA =================
def gestionar_seccion(categoria):
    st.subheader(f"Gestión de {categoria}")

    with st.form(key=f"form_{categoria}", clear_on_submit=True):
        titulo = st.text_input("Nuevo evento / tarea / recordatorio")
        col_f, col_h = st.columns(2)
        f_sel = col_f.date_input("Fecha", value=ahora.date())
        h_sel = col_h.time_input("Hora", value=ahora.time().replace(second=0, microsecond=0))
        if st.form_submit_button("Programar Evento"):
            if not titulo.strip():
                st.warning("Escribe un título.")
            else:
                try:
                    supabase.table("tasks").insert({
                        "title": titulo.strip(),
                        "category": categoria,
                        "datetime": f"{f_sel} {h_sel:%H:%M}",
                        "status": "pending",
                    }).execute()
                    refrescar()
                except Exception as e:
                    st.error(f"Error al guardar: {e}")

    items = [t for t in tareas if t.get("category") == categoria]
    st.markdown("### Listado activo")
    if not items:
        st.info(f"No hay registros en {categoria}.")
        return

    for row in items:
        hecha = row.get("status") == "done"
        vencida = not hecha and parsear_dt(row["datetime"]) < ahora_naive
        icono = "✅" if hecha else ("⚠️" if vencida else "📌")
        titulo_txt = f"~~{row['title']}~~" if hecha else f"**{row['title']}**"

        c1, c2, c3 = st.columns([5, 1, 1])
        c1.markdown(f"{icono} {titulo_txt}  \n⏰ `{row['datetime']}`")
        if c2.button("↩️" if hecha else "✔️", key=f"ok_{row['id']}", help="Marcar hecha / pendiente"):
            supabase.table("tasks").update(
                {"status": "pending" if hecha else "done"}
            ).eq("id", row["id"]).execute()
            refrescar()
        if c3.button("🗑️", key=f"del_{row['id']}", help="Borrar"):
            supabase.table("tasks").delete().eq("id", row["id"]).execute()
            refrescar()

    # Un único editor (en vez de un expander con 4 widgets por tarea)
    with st.expander("✏️ Editar una tarea"):
        mapa = {f"{r['title']} · {r['datetime']}": r for r in items}
        elegida = mapa[st.selectbox("Tarea", list(mapa), key=f"sel_{categoria}")]
        rid = elegida["id"]
        dt = parsear_dt(elegida["datetime"])

        with st.form(key=f"edit_{categoria}_{rid}"):
            n_titulo = st.text_input("Título", value=elegida["title"])
            n_cat = st.selectbox(
                "Categoría",
                CATEGORIAS,
                index=CATEGORIAS.index(elegida["category"]) if elegida.get("category") in CATEGORIAS else 2,
            )
            ce_f, ce_h = st.columns(2)
            n_f = ce_f.date_input("Fecha", value=dt.date())
            n_h = ce_h.time_input("Hora", value=dt.time())
            if st.form_submit_button("💾 Guardar cambios"):
                try:
                    supabase.table("tasks").update({
                        "title": n_titulo.strip(),
                        "category": n_cat,
                        "datetime": f"{n_f} {n_h:%H:%M}",
                    }).eq("id", rid).execute()
                    refrescar()
                except Exception as e:
                    st.error(f"Error al actualizar: {e}")


tab1, tab2, tab3, tab4 = st.tabs(
    ["📋 Suhaila", "🏠 Casa", "🌐 General", "⏰ Alarmas y Recordatorios"]
)
with tab1:
    gestionar_seccion("Suhaila")
with tab2:
    gestionar_seccion("Casa")
with tab3:
    gestionar_seccion("General")

with tab4:
    st.subheader("⏰ Alarmas, Recordatorios y Telegram")
    pendientes = [t for t in tareas if t.get("status") != "done"]
    if not pendientes:
        st.info("No hay alarmas pendientes.")

    for row in pendientes:
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.markdown(f"🔔 **[{row.get('category')}] {row.get('title')}**  \n⏰ `{row.get('datetime')}`")
        if c2.button("📲 Telegram", key=f"tg_{row['id']}"):
            ok, detalle = enviar_aviso_callmebot(
                f"🚨 RECORDATORIO MYHOME\n• [{row.get('category')}] {row.get('title')}\n⏰ {row.get('datetime')}"
            )
            st.success("¡Enviado!") if ok else st.error(f"Fallo al enviar: {detalle}")
        if c3.button("🗑️", key=f"del_alarm_{row['id']}"):
            supabase.table("tasks").delete().eq("id", row["id"]).execute()
            refrescar()
        st.markdown("---")
