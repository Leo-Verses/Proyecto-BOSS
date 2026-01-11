import streamlit as st
import pandas as pd
from datetime import datetime, date
import os
import json

st.set_page_config(page_title="Arq. Supervisor 2025", layout="wide")

# Crear carpetas si no existen
for folder in ["obras", "obras/fotos", "obras/evidencia"]:
    os.makedirs(folder, exist_ok=True)

OBRAS = {
    "rinconada": "La Rinconada – La Molina",
    "pachacutec": "Ciudad Pachacútec – Ventanilla"
}

# Presupuesto base por obra (fijo, no editable por web)
PRESUPUESTO_BASE = {
    "pachacutec": 99524.0  # Ventanilla
}

# Categorías de gasto
CATEGORIAS_GASTO = ["Materiales", "Mano de obra", "Equipos", "Transporte", "Otros"]


def slugify(txt: str) -> str:
    return (txt.lower()
            .replace(" ", "_")
            .replace("ó", "o").replace("í", "i").replace("á", "a").replace("é", "e").replace("ú", "u"))


def init_state(key: str, default):
    if key not in st.session_state:
        st.session_state[key] = default


# ====== AUTENTICACIÓN ======
def check_password():
    def password_entered():
        users = st.secrets["users"]
        if (st.session_state["password"] == users["jefe_pass"] and
                st.session_state["user"] == users["jefe_user"]):
            st.session_state["auth"] = "jefe"
        elif (st.session_state["password"] == users["pasante_pass"] and
              st.session_state["user"].startswith(users["pasante_user_prefix"])):
            st.session_state["auth"] = st.session_state["user"]
        else:
            st.session_state["auth"] = False

    if "auth" not in st.session_state:
        st.title("CONTROL DE OBRAS 2025")
        st.text_input("Usuario", key="user")
        st.text_input("Contraseña", type="password", key="password")
        st.button("INGRESAR", on_click=password_entered)
        return False

    if not st.session_state["auth"]:
        st.error("Usuario o contraseña incorrecta")
        return False

    return True


if not check_password():
    st.stop()


# ====== DETERMINAR OBRA ======
if st.session_state["auth"] == "jefe":
    obra_actual = st.sidebar.selectbox(
        "Seleccionar obra",
        options=list(OBRAS.keys()),
        format_func=lambda x: OBRAS[x]
    )
else:
    # Espera formato: "pasante-<obra>"
    obra_actual = st.session_state["auth"].split("-")[1]
    st.sidebar.success(f"Obra asignada: {OBRAS[obra_actual]}")


# ====== CARGA Y GUARDA ======
def guardar(obra, datos):
    with open(f"obras/{obra}.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False, default=str)


def cargar(obra):
    archivo = f"obras/{obra}.json"
    presupuesto_def = float(PRESUPUESTO_BASE.get(obra, 0.0))

    plantilla = {
        "info": OBRAS[obra],
        "avance": [],
        "cambios": [],
        "stock": [],
        "caja": [],
        "presupuesto_total": presupuesto_def,  # fijo por obra
        "gastos": [],  # [{fecha, responsable, tipo, detalle, monto}]
        "gasto_acumulado": 0.0
    }

    if os.path.exists(archivo):
        try:
            with open(archivo, "r", encoding="utf-8") as f:
                datos = json.load(f)
        except json.JSONDecodeError:
            st.error(f"Error al leer el archivo de la obra {obra}. El archivo podría estar corrupto.")
            datos = plantilla
    else:
        datos = plantilla
        guardar(obra, datos)
        return datos

    if not isinstance(datos, dict):
        datos = plantilla

    datos.setdefault("info", OBRAS[obra])

    for k in ["avance", "cambios", "stock", "caja"]:
        if k not in datos or not isinstance(datos[k], list):
            datos[k] = []

    if "gastos" not in datos or not isinstance(datos.get("gastos"), list):
        datos["gastos"] = []

    # PRESUPUESTO TOTAL (FIJO POR OBRA)
    datos["presupuesto_total"] = float(PRESUPUESTO_BASE.get(obra, datos.get("presupuesto_total", 0.0) or 0.0))

    # Recalcular acumulado
    gasto_acum = 0.0
    for g in datos["gastos"]:
        try:
            gasto_acum += float(g.get("monto", 0) or 0)
        except:
            pass
    datos["gasto_acumulado"] = float(gasto_acum)

    guardar(obra, datos)
    return datos


datos = cargar(obra_actual)


# Semaforo
def calcular_totales_gastos(gastos, hoy_str):
    gasto_acumulado = 0.0
    gasto_diario = 0.0
    for g in gastos:
        try:
            m = float(g.get("monto", 0))
        except:
            m = 0.0
        gasto_acumulado += m
        if str(g.get("fecha", "")) == hoy_str:
            gasto_diario += m
    return float(gasto_diario), float(gasto_acumulado)


def semaforo_porcentaje(pct):
    if pct is None:
        return ("#95a5a6", "SIN DATOS (presupuesto total no definido)")
    if pct <= 95:
        return ("#2ecc71", f"VERDE ({pct:.1f}%)")
    if pct <= 100:
        return ("#f1c40f", f"ÁMBAR ({pct:.1f}%)")
    return ("#e74c3c", f"ROJO ({pct:.1f}%)")


def recalcular_gasto_acumulado(datos_obra):
    gasto_acum = 0.0
    for g in datos_obra.get("gastos", []):
        try:
            gasto_acum += float(g.get("monto", 0) or 0)
        except:
            pass
    datos_obra["gasto_acumulado"] = float(gasto_acum)


# ====== UI ======
st.title(f"Obra: {OBRAS[obra_actual]}")

if st.session_state["auth"] == "jefe":
    st.sidebar.success("MODO JEFE – Acceso total")
else:
    st.sidebar.info("MODO PASANTE – Solo parte diario de hoy")

# Fecha fija del sistema
hoy = date.today()
hoy_str = str(hoy)

# ====== SEMÁFORO (AL INICIO) ======
presupuesto_total = float(datos.get("presupuesto_total", 0.0))
gastos = datos.get("gastos", [])
gasto_diario, gasto_acumulado = calcular_totales_gastos(gastos, hoy_str)

pct = None
if presupuesto_total > 0:
    pct = (gasto_acumulado / presupuesto_total) * 100.0

color, estado = semaforo_porcentaje(pct)

st.subheader("Semáforo de presupuesto (control de rentabilidad)")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Presupuesto total", f"S/ {presupuesto_total:,.2f}" if presupuesto_total > 0 else "—")
c2.metric("Gasto diario (hoy)", f"S/ {gasto_diario:,.2f}")  # suma de todos los registros HOY
c3.metric("Gasto acumulado", f"S/ {gasto_acumulado:,.2f}")
c4.metric("% consumido", f"{pct:.1f}%" if pct is not None else "—")

st.markdown(
    f"""
    <div style="display:flex;align-items:center;gap:12px;padding:14px;border:1px solid rgba(255,255,255,0.15);border-radius:12px;">
      <div style="width:18px;height:18px;border-radius:50%;background:{color};box-shadow:0 0 10px {color};"></div>
      <div style="font-size:16px;"><b>{estado}</b></div>
      <div style="opacity:0.8;font-size:14px;">
        &nbsp;| Verde ≤95% &nbsp;| Ámbar 96–100% &nbsp;| Rojo &gt;100%
      </div>
    </div>
    """,
    unsafe_allow_html=True
)

st.divider()

# ====== PARTE DIARIO ======
st.header("Parte Diario del Día")

# Flash OK
flash_key = f"flash_ok_{obra_actual}"
if st.session_state.get(flash_key):
    st.success(st.session_state[flash_key])
    st.session_state[flash_key] = ""

base_key = f"{obra_actual}_{hoy_str}"

# Keys para reset
k_nombre = f"pd_nombre_{base_key}"
k_avance = f"pd_avance_{base_key}"
k_obs = f"pd_obs_{base_key}"

# Uploader versionado (para limpiar fotos)
uploader_ver_key = f"pd_uploader_ver_{base_key}"
init_state(uploader_ver_key, 0)

reset_flag_key = f"pd_reset_{base_key}"
init_state(reset_flag_key, False)

# Inicializar solo nombre y observaciones
init_state(k_nombre, st.session_state.get("user", ""))
init_state(k_obs, "")

def det_key(cat: str) -> str:
    return f"det_{base_key}_{slugify(cat)}"

def mon_key(cat: str) -> str:
    return f"mon_{base_key}_{slugify(cat)}"

# Reset seguro: ANTES de crear widgets
if st.session_state.get(reset_flag_key, False):
    for cat in CATEGORIAS_GASTO:
        st.session_state[det_key(cat)] = ""
        st.session_state[mon_key(cat)] = 0.0

    st.session_state[k_nombre] = st.session_state.get("user", "")
    st.session_state[k_obs] = ""
    st.session_state.pop(k_avance, None) 

    st.session_state[uploader_ver_key] += 1 
    st.session_state[reset_flag_key] = False

# Widgets
responsable = st.text_input("Tu nombre", key=k_nombre)

st.subheader("Gastos del día")
st.caption(f"Fecha actual: {hoy.strftime('%d/%m/%Y')}")

h1, h2, h3 = st.columns([2, 6, 2])
h1.markdown("**Tipo**")
h2.markdown("**Detalle**")
h3.markdown("**Monto (S/)**")

for cat in CATEGORIAS_GASTO:
    init_state(det_key(cat), "")
    init_state(mon_key(cat), 0.0)

    c1, c2, c3 = st.columns([2, 6, 2])
    c1.write(cat)

    c2.text_input(
        "Detalle",
        key=det_key(cat),
        label_visibility="collapsed"
    )

    c3.number_input(
        "Monto (S/)",
        key=mon_key(cat),
        label_visibility="collapsed",
        min_value=0.0,
        step=10.0,
        format="%.2f"
    )

# TOTAL EN TIEMPO REAL
total_hoy = sum(float(st.session_state.get(mon_key(cat), 0.0) or 0.0) for cat in CATEGORIAS_GASTO)
st.metric("Monto total diario", f"S/ {total_hoy:,.2f}")

avance = st.slider("Avance logrado hoy (%)", 0, 30, 5, key=k_avance)
obs = st.text_area("Observaciones", key=k_obs)

# Uploader fotos (mínimo 3 para PASANTE)
fotos_key = f"fotos_{base_key}_v{st.session_state[uploader_ver_key]}"
fotos = st.file_uploader(
    "Fotos del avance (mínimo 3)",
    accept_multiple_files=True,
    type=["jpg", "png", "jpeg"],
    key=fotos_key
)

enviar = st.button("ENVIAR PARTE DIARIO", type="primary")

if enviar:
    # Validación fotos para PASANTE
    if "pasante" in st.session_state["auth"] and (not fotos or len(fotos) < 3):
        st.error("¡Sube mínimo 3 fotos!")
        st.stop()

    # Guardar fotos
    rutas_fotos = []
    if fotos:
        for f in fotos:
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            ruta = f"obras/fotos/{obra_actual}_{hoy_str}_{timestamp}_{f.name}"
            with open(ruta, "wb") as file:
                file.write(f.getbuffer())
            rutas_fotos.append(ruta)

    # Guardar parte diario (avance)
    datos["avance"].append({
        "fecha": hoy_str,
        "responsable": responsable,
        "avance": avance,
        "obs": obs,
        "fotos": rutas_fotos
    })

    # Guardar gastos del día (solo montos > 0)
    for cat in CATEGORIAS_GASTO:
        detalle = str(st.session_state.get(det_key(cat), "")).strip()
        monto = float(st.session_state.get(mon_key(cat), 0.0) or 0.0)

        if monto > 0:
            datos["gastos"].append({
                "fecha": hoy_str,
                "responsable": st.session_state.get("user", "").strip(),
                "tipo": cat,
                "detalle": detalle,
                "monto": monto
            })

    recalcular_gasto_acumulado(datos)
    guardar(obra_actual, datos)

    st.session_state[reset_flag_key] = True
    st.session_state[flash_key] = "¡Parte diario y gastos registrados correctamente!"
    st.rerun()

# ====== HISTORIAL DE AVANCES ======
st.header("Historial de Avances")
df_avance = pd.DataFrame(datos.get("avance", []))

if not df_avance.empty:
    df_avance["fecha"] = pd.to_datetime(df_avance["fecha"], errors="coerce")
    df_avance = df_avance.sort_values(by="fecha", ascending=False)

    for _, row in df_avance.iterrows():
        fecha_txt = row["fecha"].strftime("%d/%m/%Y") if pd.notnull(row["fecha"]) else str(row.get("fecha", ""))
        with st.expander(
            f"Avance del {fecha_txt} - Responsable: {row.get('responsable', '')} ({row.get('avance', 0)}%)"
        ):
            st.write(f"*Observaciones:* {row.get('obs', '')}")
            if "fotos" in row and row["fotos"]:
                st.write("*Fotos del avance:*")
                cols = st.columns(min(len(row["fotos"]), 3))
                for i, foto_path in enumerate(row["fotos"]):
                    if os.path.exists(foto_path):
                        with cols[i % 3]:
                            st.image(foto_path, caption=os.path.basename(foto_path), use_container_width=True)
                    else:
                        with cols[i % 3]:
                            st.warning(f"No se encontró la imagen: {foto_path}")
else:
    st.info("No hay partes diarios registrados para esta obra aún.")
