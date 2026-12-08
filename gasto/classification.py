"""Names for the codes in local budgets.

Spain's local budget structure: Orden EHA/3565/2008, amended by Orden
HAP/419/2014 (BOE-A-2014-2922). The first two digits of a programme are its
spending policy (política de gasto); the first digit of an economic code is
its chapter (capítulo).
"""

POLICIES = {
    "01": "Deuda pública",
    "11": "Justicia",
    "12": "Seguridad y protección civil (administración general)",
    "13": "Seguridad y movilidad ciudadana",
    "15": "Vivienda y urbanismo",
    "16": "Bienestar comunitario",
    "17": "Medio ambiente",
    "21": "Pensiones",
    "22": "Otras prestaciones a favor de empleados",
    "23": "Servicios sociales y promoción social",
    "24": "Fomento del empleo",
    "31": "Sanidad",
    "32": "Educación",
    "33": "Cultura",
    "34": "Deporte",
    "41": "Agricultura, ganadería y pesca",
    "42": "Industria y energía",
    "43": "Comercio, turismo y pymes",
    "44": "Transporte público",
    "45": "Infraestructuras",
    "46": "Investigación, desarrollo e innovación",
    "49": "Otras actuaciones de carácter económico",
    "91": "Órganos de gobierno",
    "92": "Servicios de carácter general",
    "93": "Administración financiera y tributaria",
    "94": "Transferencias a otras administraciones públicas",
}

# What a policy is about, in a few plain words, for people who do not read budgets.
POLICY_HINTS = {
    "01": "intereses y devolución de préstamos",
    "13": "policía local, tráfico, bomberos",
    "15": "vivienda, urbanismo, calles y vías públicas",
    "16": "limpieza, basuras, agua, alumbrado, cementerios",
    "17": "parques, jardines y medio ambiente",
    "23": "servicios sociales, igualdad, mayores, juventud",
    "24": "empleo y formación",
    "31": "salud y consumo",
    "32": "colegios: mantenimiento y servicios",
    "33": "museos, bibliotecas, fiestas y cultura",
    "34": "instalaciones y actividades deportivas",
    "43": "turismo y comercio",
    "44": "autobuses de la EMT",
    "91": "alcaldía y concejales",
    "92": "administración general del Ayuntamiento",
    "93": "gestión de impuestos y finanzas",
}

SPENDING_CHAPTERS = {
    "1": "Personal",
    "2": "Bienes y servicios",
    "3": "Intereses",
    "4": "Transferencias corrientes",
    "5": "Fondo de contingencia",
    "6": "Inversiones",
    "7": "Transferencias de capital",
    "8": "Activos financieros",
    "9": "Devolución de préstamos",
}

INCOME_CHAPTERS = {
    "1": "Impuestos directos",
    "2": "Impuestos indirectos",
    "3": "Tasas y precios públicos",
    "4": "Transferencias corrientes",
    "5": "Ingresos patrimoniales",
    "6": "Venta de inversiones",
    "7": "Transferencias de capital",
    "8": "Activos financieros",
    "9": "Préstamos recibidos",
}

# The Ayuntamiento itself, as opposed to its bodies and companies. The code
# changed in 2019.
MAIN_ENTITIES = {"77777", "2"}


def policy(programme: str) -> str:
    return programme.zfill(4)[:2] if programme else ""
