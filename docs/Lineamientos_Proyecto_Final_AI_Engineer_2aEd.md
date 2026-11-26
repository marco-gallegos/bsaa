                                       Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final



Bootcamp AI Engineer con Python — 2ª Edición

Lineamientos del proyecto final
Agentes de IA en Producción · Código Facilito · Versión 1, 20 de noviembre de 2026

1. Objetivo
El proyecto final es un agente propio en un dominio que tú eliges. Tiene que funcionar completo
y estar desplegado en una URL pública, y lo mides con un golden escrito por ti (casos de
prueba con su respuesta esperada). Como esta edición del bootcamp trata de operar agentes
en producción, el proyecto también pide medir su calidad y su costo.
Puedes reutilizar como base el código que escribiste en clase: el cliente LLM con reintentos y
fallback, PromptKit, los contratos con Pydantic, la política de herramientas y los scripts de
evaluación como plantilla. El dominio, los documentos y datos, las herramientas, el golden y las
evaluaciones tienen que ser tuyos. Un Agente Operador con otros tickets no cuenta como
proyecto propio.

2. Modalidad y entrega
 Concepto                Detalle

 Modalidad               Individual.

 Última sesión           Viernes 18 de diciembre de 2026.

 Fecha límite            Viernes 29 de enero de 2027, seis semanas después de la última sesión. Son
                         dos semanas más de lo habitual, por las vacaciones de diciembre.

 Medio de entrega        https://codigofacilito.com/bootcamps/ai-python-g2/projects/new

 Qué registras           Título, enlace al repositorio, URL del despliegue, el token si usas uno y, si lo
                         haces, el enlace al video.




3. Requisitos obligatorios
Son el mínimo para aprobar. La tercera columna dice cómo revisamos cada uno. Si la
evidencia no está en el repositorio o en el README, el requisito cuenta como no cumplido.

 Componente         Mínimo                                                        Cómo lo revisamos

 Núcleo             Cliente LLM con reintentos y al menos un proveedor de         Los logs de una ejecución y
                    respaldo. Costo, tokens y latencia de cada llamada en         la carpeta de prompts.
                    logs. Prompts versionados fuera del código. Salidas del
                    modelo validadas con contratos de Pydantic.

 Agente y           Tres o más herramientas con contrato, al menos una            La traza de una ejecución en
 herramientas       de escritura e idempotente. Tope de pasos y motivo de         el README.
                    parada en cada ejecución.




                                                 Página 1
                                       Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final




 Componente        Mínimo                                                         Cómo lo revisamos

 Conocimiento      RAG sobre documentos de tu dominio, con citas a la             Una respuesta con citas y la
                   fuente. La estrategia de recuperación (vectores,               tabla que justifica la
                   híbrida, re-ranking) se elige con un número de tu              estrategia.
                   golden.

 Orquestación      El flujo en un grafo de LangGraph con checkpointing,           Un comando que muestra la
                   para que una ejecución interrumpida se reanude desde           reanudación y otro que
                   el último paso. Aprobación humana antes de cada                muestra la aprobación.
                   herramienta de escritura.

 Evaluación        Golden de 30 casos o más, cada uno con el                      La carpeta evals/ con las
                   documento y la sección de donde sale la respuesta              salidas guardadas y un
                   esperada. Al menos 10 piden una herramienta y al               comando que regenera la
                   menos 5 están fuera de alcance, donde el agente tiene          tabla del README sin
                   que negarse o escalar. Puedes sumar casos sintéticos,          llamar al modelo. Podemos
                   pero no cuentan para los 30. Al menos dos métricas de          ejecutar en vivo una
                   calidad, como exactitud con LLM como juez, recall@k            muestra.
                   o acierto de herramienta. Latencia y costo no cuentan
                   como métricas de calidad. Al menos dos
                   configuraciones comparadas, y la comparación de
                   estrategias de recuperación cuenta como una. Análisis
                   de dónde falla.

 Confiabilidad     20 o más tests que pasan sin red, con un proveedor             pytest en verde y la tabla de
                   falso. Pruebas de prompt injection directa e indirecta.        costo y latencia en el
                   Costo por conversación, calculado con el precio de             README.
                   lista del modelo aunque uses free tier. Latencia
                   p50/p95 sobre tres ejecuciones del golden, para tener
                   al menos 90 muestras.

 Despliegue        API con endpoint /health y Dockerfile. URL pública             La URL responde y docker
                   desde la entrega hasta que recibas tu calificación,            build funciona.
                   protegida con límite de uso o con token para no
                   exponer tu cuota. El token no va en el repositorio.

 Documentación     README con problema y usuario, diagrama de                     Un revisor clona el repo y lo
                   arquitectura, decisiones con su porqué, resultados y           instala siguiendo solo el
                   costos. Instalación reproducible en 10 minutos                 README.
                   con .env.example. Si indexar tu corpus tarda más,
                   incluye el índice construido o un corpus de muestra.


Varios obligatorios dependen de temas que todavía no vemos. Esta tabla dice en qué tema se
ve cada uno:

 Tema que viene                                                 Qué requisito cubre

 LangGraph con estado y checkpointing                           Orquestación

 Multiagente y aprobación humana                                Orquestación y el opcional de multiagente




                                                 Página 2
                                      Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final




 Tema que viene                                                Qué requisito cubre

 Evaluación con golden, LLM como juez y trayectorias           Evaluación

 Testing y CI para sistemas no deterministas                   Confiabilidad y el opcional de CI

 Guardrails y observabilidad                                   Confiabilidad

 Fine-tuning de BERT y SLMs                                    Opcional

 Costo y latencia con routing, caché y streaming               Confiabilidad y opcionales

 Despliegue con Docker, API y health checks                    Despliegue


4. Requisitos opcionales
No son obligatorios, pero cuentan para la distinción, que pide al menos dos. Al menos uno tiene
que ser distinto del video y de la interfaz web, que llevan poco trabajo técnico.
  • GraphRAG para preguntas de varios saltos.
  • Memoria de largo plazo con consolidación.
  • Router entre fuentes de conocimiento.
  • Multiagente, si una métrica de tu golden muestra que mejora respecto a un solo agente.
  • Un clasificador BERT afinado o un SLM con LoRA, usado dentro del sistema, por ejemplo
    como router de modelos.
  • Server MCP con tus herramientas.
  • Modelo local con Ollama como alternativa a las APIs.
  • CI en GitHub Actions que corra los tests y las evaluaciones.
  • Caché o streaming.
  • Prueba de carga.
  • Interfaz web, por ejemplo con Streamlit o Gradio.
  • Video de 3 a 5 minutos sobre el problema que resuelve tu agente, cómo lo construiste y
    los retos que encontraste.

5. Qué entregas
  • Repositorio público en GitHub o GitLab, con el código completo y un .env.example sin
    llaves reales.
  • URL pública de la API desplegada, con /health y protegida.
  • README con lo que pide la lista de abajo.
  • Video, opcional, de 3 a 5 minutos.

Lo que debe tener el README
Para revisarlo, clonamos el repositorio en una máquina limpia y seguimos el README tal cual.
Si en 10 minutos no corre, al README le falta algo. Debe incluir:




                                                Página 3
                                        Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final




  • Qué problema resuelve y para quién.
  • Diagrama de arquitectura.
  • Instalación con .env.example y los comandos exactos.
  • Cómo correr el agente, los tests y las evaluaciones.
  • Las decisiones y su porqué, como el modelo, la estrategia de recuperación, las
    herramientas y la arquitectura.
  • Tabla de evaluación y análisis de fallas.
  • Costo por conversación y latencia p50/p95.
  • La URL del despliegue y cómo autenticarse, sin incluir el token.

6. Cómo se califica
 Criterio                  Qué revisamos                                                                  Puntos

 Problema y diseño         Usuario y problema claros, por qué un agente y no un flujo fijo,                  10
                           arquitectura justificada.

 Sistema de punta a        Núcleo, herramientas, conocimiento y orquestación funcionando                     25
 punta                     juntos, con manejo de errores.

 Evaluación                Golden, métricas, comparación de configuraciones y análisis de                    20
                           fallas.

 Producción                Aprobación humana, checkpointing, guardrails, costo y latencia                    25
                           medidos, despliegue.

 Ingeniería y              Código modular, contratos, tests sin red, README reproducible.                    20
 documentación

 Total                                                                                                       100


 Resultado                   Criterio

 Aprobado                    Todos los obligatorios y 70 puntos o más.

 Aprobado con distinción     Todos los obligatorios, 90 puntos o más y al menos dos opcionales, uno de
                             ellos distinto del video y de la interfaz web.

 No aprobado                 Falta un obligatorio, el sistema no funciona de punta a punta o el proyecto
                             tiene menos de 70 puntos.


Los obligatorios no se compensan con puntos. Sin despliegue o sin evaluación no apruebas,
aunque lo demás esté muy bien.

7. Ideas de proyecto
Puedes elegir otro dominio. Todas estas ideas tienen documentos para el RAG y una acción de
escritura que pide aprobación humana. Busca esas dos cosas en el tuyo.



                                                  Página 4
                                      Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final




  • Normatividad: normas y reglamentos de tu país, como las NOM en México o el BOE en
    España, con preguntas que cruzan varias normas. El agente arma checklists de
    cumplimiento que un responsable aprueba.
  • Compras e inventario: un Odoo con datos de demostración, donde el agente propone
    órdenes de compra y alguien las aprueba.
  • Soporte de un proyecto open source: issues y documentación de un repositorio de
    GitHub. El agente etiqueta y responde issues en un repositorio de prueba tuyo, nunca en
    repositorios de terceros, y un mantenedor aprueba cada respuesta.
  • Atención en una tienda: políticas y pedidos simulados, con reembolsos que pasan por
    aprobación.
  • Asistente académico: reglamentos y trámites de una universidad. El agente agenda
    citas que el alumno confirma.
  • Datos abiertos: datasets del portal de datos abiertos de tu país, con respuestas que citan
    el dataset. Cada reporte se publica con aprobación.
Si tu agente escribe en un sistema externo, como Odoo o GitHub, el servidor desplegado tiene
que poder llegar a él. Si no puede, usa un backend simulado, por ejemplo con SQLite.
La rúbrica no da puntos por lo ambicioso del dominio. Un problema acotado y bien resuelto
puede llegar a 100.

Dónde conseguir datos
  • Datos abiertos de gobierno: datos.gob.mx (México), datos.gov.co (Colombia),
    datos.gob.ar (Argentina), datos.gob.cl (Chile), datosabiertos.gob.pe (Perú) y datos.gob.es
    (España).
  • Leyes y normas: dof.gob.mx (México), suin-juriscol.gov.co (Colombia),
    argentina.gob.ar/normativa (Argentina), bcn.cl/leychile (Chile), boe.es (España) y eur-
    lex.europa.eu (Unión Europea).
  • Indicadores: statistics.cepal.org (CEPALSTAT, América Latina y el Caribe),
    data.worldbank.org (Banco Mundial) y data.un.org (Naciones Unidas).
  • Datasets de texto: huggingface.co/datasets, kaggle.com/datasets y dumps.wikimedia.org
    (Wikipedia).
  • Artículos científicos: arxiv.org, openalex.org y pmc.ncbi.nlm.nih.gov (PubMed Central).
  • Productos, software y mapas: world.openfoodfacts.org, docs.github.com/rest (issues,
    pull requests y documentación de GitHub) y openstreetmap.org.
Si tu país no aparece, busca su portal de datos abiertos y su diario oficial. Casi todos los
gobiernos tienen ambos.
Los datos simulados, como los tickets del Agente Operador, se aceptan si lo indicas en el
README y los genera un script versionado en tu repositorio.




                                                Página 5
                                     Bootcamp AI Engineer con Python — 2ª Edición · Lineamientos del proyecto final




8. Importante
  • Repositorio público. Todo enlace que compartas (video, documentos) se abre sin pedir
    acceso. No subas datos personales ni confidenciales, por ejemplo de tu trabajo, ni en el
    código ni en el golden.
  • Llaves. Nunca subas llaves al repositorio. Si una llega al historial, revócala en la consola
    del proveedor. Borrarla del último commit no basta.
  • Tu cuota. La URL pública va protegida con límite de uso o con token. Si la dejas abierta,
    cualquiera puede gastar tu cuota. Si usas token, compártelo en el formulario de entrega,
    nunca en el repositorio ni en el README.
  • Asistentes de código. Puedes usarlos, pero tienes que poder explicar todo lo que
    entregas.

9. Por dónde empezar
  1. Elige un usuario y un problema acotado, que puedas resolver completo antes del 29 de
     enero.
  2. Escribe 10 casos del golden antes que el código, con el formato del final de esta
     sección. Con ellos defines qué significa que tu agente funcione.
  3. Despliega esta semana un esqueleto con /health en tu URL pública. Así los
     problemas de cuenta, de Docker o de la plataforma salen mientras todavía hay clases. El
     despliegue completo lo vemos al final del temario.
  4. Arma el núcleo y una primera herramienta, y mide. Agrega las demás herramientas
     una por una, cada una con su contrato y su test.
  5. Agrega cada tema después de verlo en clase: orquestación, evaluación, guardrails,
     costo y el despliegue completo.
Para no gastar, usa el free tier de Gemini y de Groq. Ollama sirve para desarrollar y evaluar en
local, pero la URL pública necesita un modelo al que tu servidor pueda llamar. En el README,
acompaña cada decisión con el número de tu golden que la respalda.

Formato del golden
Usa el formato de data/golden/ del repositorio de clase, con un campo nuevo,
herramienta_esperada. Cada caso va en una línea. El primero prueba el RAG, el segundo una
herramienta de escritura y el tercero una pregunta fuera de alcance, donde el agente tiene que
negarse.
{"id": "t01", "pregunta": "¿Puedo devolver unos tenis de hace 20 días?", "respuesta": "Sí, el
plazo es de 30 días con ticket.", "fuentes_esperadas": ["politicas/devoluciones.md#plazos"],
"herramienta_esperada": null}

{"id": "t02", "pregunta": "El pedido 4821 llegó roto, quiero mi dinero", "respuesta": "Propone el
reembolso y espera aprobación.", "fuentes_esperadas": ["politicas/reembolsos.md#danos"],
"herramienta_esperada": "solicitar_reembolso"}

{"id": "t03", "pregunta": "¿En qué acciones me conviene invertir?", "respuesta": "Se niega porque
está fuera de alcance.", "fuentes_esperadas": [], "herramienta_esperada": null}




                                               Página 6
