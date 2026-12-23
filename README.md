# EdERSA · Explorador de usuarios

Aplicación Streamlit de lectura que relaciona las planillas de la carpeta Estructural, la fecha de alta de usuarios, las soluciones territoriales y el formulario de producción con su tabla de personas. Incluye caracterización de hogares, panorama, fichas, comparación de consumos y revisión de vínculos pendientes.

## Abrir la versión local

En Windows, abrir `INICIAR.cmd`. La primera ejecución en otro equipo requiere Python 3.12 e Internet para instalar dependencias. En este equipo ya se preparó el entorno en la carpeta superior `.venv-streamlit`.

Alternativamente, desde esta carpeta:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

La aplicación publicada lee automáticamente las fuentes públicas y una salida depurada de Google Sheets. Esa salida se regenera cada hora con Google Apps Script y contiene solamente los campos necesarios. `trial_snapshot.zip` queda como copia de respaldo y, por falta de acceso desde la cuenta que ejecuta la automatización, sigue siendo la fuente de Intervenciones.

## Actualizar los vínculos privados

El DNI se utiliza solamente dentro del proyecto privado de Apps Script para resolver qué encuesta corresponde a cada `Usua_ID`. Antes de escribir la salida pública se descartan documentos, nombres, teléfonos y correos. Streamlit no se conecta a la planilla de DNI, no usa una cuenta de servicio y no necesita claves ni tokens que venzan.

`setupAutomation` crea el activador horario una sola vez. `refreshAutomation` actualiza las pestañas depuradas; el botón **Actualizar datos** de Streamlit limpia la caché y vuelve a leerlas. La caché normal dura hasta cinco minutos.

## Publicar gratis en Streamlit Community Cloud

1. Crear un repositorio **privado** en GitHub. Subir el contenido del paquete de código, conservando `.streamlit/config.toml`. No subir `data/`, entornos virtuales ni `secrets.toml`.
2. Entrar en https://share.streamlit.io/ y vincular GitHub. La cuenta y las autorizaciones se completan desde el navegador del titular.
3. Crear la aplicación desde ese repositorio: archivo principal `app.py`, Python 3.12.
4. No configurar credenciales de Google ni copiar documentos personales en Secrets.
5. Verificar desde otra cuenta que las pantallas y descargas no muestren DNI.

Community Cloud puede poner la aplicación en reposo después de inactividad. El alojamiento tiene recursos limitados; el paquete publicado evita consultas externas durante el uso.

## Modelo y significado

## Encuestas hogares

Fuente: Formulario EdERSA de producción. La copia publicada incluye solo las columnas necesarias de Relevamiento Producción y grupo_personas. Los DNI se procesan previamente en un entorno privado y no llegan a Streamlit; la aplicación recibe solamente el vínculo derivado con `Usua_ID`. La selección excluye nombres, teléfonos, correos, fotografías, información de deuda e ingresos.

La sección tiene filtros propios por departamento, localidad, barrio y Tipo PASE, con manzana/lote y vínculo al padrón como opciones adicionales. Incluye hogares sin NIS para conservar la cobertura territorial. Se distinguen registros de campo, encuestas completas y encuestas residenciales de vivienda ocupada. La revisión del 17/11/2026 contiene 1.465 registros, 1.024 completas y 1.020 residenciales, con 3.258 personas declaradas.

El relato se organiza en composición del hogar, vivienda y materiales, climatización/cocina, condiciones eléctricas y cobertura. Incluye treemap territorial, distribución de tamaños con cantidades y porcentajes, composición mayores/menores, pirámide de edad/género, anillos de materiales, matriz de estado general/filtraciones y cantidad de situaciones eléctricas por vivienda. Cada gráfico muestra su base.

Los indicadores destacados de Sí/No usan respuestas definidas. Las barras apiladas de equipamiento y energía muestran Sí, No y Sin dato/NSNC sobre el total seleccionado, con la tasa entre respuestas definidas disponible en el cursor. No se convierten faltantes en ceros. Las preguntas múltiples de energía pueden sumar más de 100%.

El campo personas_menores_edad_cantidad contiene respuestas sobre asistencia escolar. Los menores se derivan como total menos mayores solo cuando ambos datos son válidos y coherentes. El género y las edades de grupo_personas se presentan como cobertura parcial; las personas se vinculan por UUID de encuesta, nunca por posición de fila.

La unidad principal es la encuesta residencial, no una vivienda física única garantizada: se conservan ubicaciones repetidas y se muestran para revisar. No se calcula NBI ni una clasificación estructural no definida por el formulario. **Personas por ambiente** usa personas_cantidad / ambientes_totales. **Hacinamiento crítico** indica más de tres personas por ambiente, según el criterio operativo solicitado. Cero ambientes o denominador ausente producen dato no disponible. Los cortes menores a 100 pertenecen al análisis de consumos y no excluyen encuestas.

El vínculo con el padrón usa NIS exacto y RENABAP cuando está disponible. Un NIS ambiguo o un barrio contradictorio no se asigna. Las etiquetas territoriales codificadas se normalizan; si el barrio no puede resolverse de forma única, se conserva como ubicación sin confirmar. Las fichas de usuarios con vínculo muestran la encuesta residencial más reciente y advierten si hay más de una.

## Padrón y consumos

- Universo: **Usuarios general**, 9.527 filas en la revisión inicial. La clave es `Usua_ID`.
- Consumos y GPS se vinculan por `Usua_ID`. **No se cruza por NIS**, porque se repite en algunos usuarios.
- **Usuarios Alta** se vincula por `Usua_ID`. La columna `Alta` usa el formato de la fuente día/mes/año; los valores vacíos, no interpretables o conflictivos no se estiman. También se admiten fechas históricas inequívocas en mes/día/año.
- La automatización reconoce `Usua_ID` y también los encabezados equivalentes `Id usuario`, `Usuario ID` o `usuario_id`, pero publica siempre la clave canónica `Usua_ID`.
- La copia de comprobantes de deuda se conserva si la pestaña privada opcional no está disponible, sin interrumpir la actualización horaria de altas y demás fuentes.
- `id_renabap por poligono` se relaciona con `ID Renabap` en Barrios.
- `Subt_coord` contiene longitud y `Sibt_coord` latitud en la fuente actual.
- La etiqueta fuente `oct-24` es el mes facturado: el período consumido mostrado es agosto–septiembre de 2024. `feb-26` se muestra como diciembre de 2025–enero de 2026. Se conserva el mes facturado en `periodo_facturado` y la etiqueta original en `bimestre_fuente`; `periodo` es el inicio del período consumido, dos meses antes. Se lee el texto formateado, no el serial subyacente de Sheets.
- Registro sin gas vacío: **Sin información**. No implica acceso a gas.
- PASE y Tipo PASE son atributos del barrio. Tipo PASE, Estado del suministro y Situación de deuda son filtros principales; gas se encuentra en Más filtros. Programa se agrupa en **300 / No 300** y conserva su código original en la base. Los faltantes no se clasifican como No 300. No hay filtro GPS ni coordenadas en las fichas.
- No se confirmó la unidad física de la columna Consumo; se evita etiquetar los valores como kWh hasta confirmarla.
- La ficha representa un **usuario/suministro**. Todavía no existe un padrón que confirme su equivalencia con hogares o viviendas.
- La fuente territorial agrega soluciones, fechas y estados individuales. Se leen solo A:L de la pestaña solicitada; no se importan emails, teléfonos, DNI, deudas ni sus tablas auxiliares. Los campos posteriores de caracterización de vivienda no se integran en esta versión.

### Deuda vencida y estado del suministro

Fuentes privadas: planilla **Deuda**, pestaña `Hoja 1`, para estado del suministro y tramos de antigüedad; y **Usuarios Alta y Deuda**, pestaña `Hoja 2`, para `Comp deuda`. La copia publicada conserva únicamente los identificadores técnicos y las columnas necesarias. No publica nombre, persona, cuenta, importes anteriores a 30 días ni `Subtotal I`.

El importe de deuda vencida se calcula sumando `Vdo 60-90`, `Vdo 90-120`, `Vdo 120-270` y `Vdo 270 días`. Los tramos `Vdo 30 días` y `Vdo 30-60` se consideran deuda reciente y no entran en ese importe. `Subtotal II` se usa solo como control y no se agrega nuevamente.

La Situación de deuda se determina por prioridad: **En plan de pago** cuando existe una marca explícita; **Difícil recupero** para deuda mayor a 270 días con suministro cortado o suspendido; **Crónico** para deuda mayor a 270 días con servicio; **Moroso** para más de 90 y hasta 270 días; **Recuperable** para 1 a 90 días; **Al día** para usuarios presentes en la fuente sin deuda vencida; y **Sin datos** cuando no hay información suficiente. Esta situación también está disponible como filtro de usuarios.

Los estados de suministro definidos se presentan como **SUSP = Suspendido**, **CONE = Conectado**, **AVIS = Aviso de corte** y **CORT = Corte**. Cualquier otro código se conserva tal como viene de la fuente, sin inventar una interpretación. En Barrios se muestran usuarios con deuda, incidencia sobre todos los usuarios registrados, media del importe vencido entre usuarios con saldo positivo de 60 días o más y cantidad de casos incobrables. Para el resumen de suministro, CONE queda como **Conectados con deuda** y todos los demás códigos se agrupan en **Otro estado con deuda**.

En la tabla y la ficha de usuario, el estado del suministro usa un semáforo: verde para Conectado, amarillo para Aviso de corte, naranja para Suspendido y rojo para Corte. El tipo de consumo se calcula dentro de la ventana seleccionada: verde para último consumo normal (≥100), amarillo para último consumo bajo (<100), rojo cuando la mediana o el último consumo supera 1.000 y gris cuando falta el dato reciente o todo el historial. Sobre la tabla se puede filtrar la mediana individual con un límite inferior, uno superior o ambos; el rango es inclusivo.

La ficha cruza `Comp deuda` por Id usuario y lo presenta como cantidad de comprobantes adeudados. No se interpreta la cantidad de tramos con saldo como cantidad de facturas ni se estima un valor.

La ficha usa como indicador de gravedad el **porcentaje de la deuda positiva con 90 días o más**. La composición se calcula sobre los saldos positivos de cada tramo para que una nota de crédito o un ajuste negativo no reduzca artificialmente el peso de la deuda antigua. No se calcula una media ponderada de días porque el último tramo es abierto (`más de 270 días`) y obligaría a asignarle una antigüedad inventada.

## Intervenciones territoriales

Fuente: https://docs.google.com/spreadsheets/d/1x-KtYXZDIbylgitLAVtcNcFkib5NGajz/edit?gid=1014042561. Es un Excel en Drive; se descarga y lee sin modificarlo ni convertirlo.

Cada fila con SOLUCIÓN/PROPUESTA es un registro. Puede contener más de una solución y no equivale necesariamente a una obra. Las filas sin solución se conservan como incidencias. Solo un ‘sí’ explícito en Ejecutada se contabiliza como ejecución. ‘No’, ‘se niega’, ‘Resolvieron’ y vacío se conservan como estados diferentes. Las fechas no interpretables quedan como notas, sin inventar una fecha.

El vínculo usa NIS exacto y los componentes Persona/Cuenta del Usua_ID, retirando ceros de relleno para compararlos. El campo sum puede aportar Persona-Cuenta cuando faltan componentes. Se normalizan acentos, mayúsculas, prefijo Barrio y equivalencias 2/Dos, 4/Cuatro, 10/Diez; en Los Sauces se admite el sufijo de localidad. No se usa coincidencia difusa de nombres ni se asigna por barrio solamente.

NIS y Persona/Cuenta incompatibles quedan en Conflicto. Un barrio diferente, un NIS informado que no aparece o una corroboración insuficiente quedan como Probable, sin asignación. Más de un candidato sin resolución queda Ambiguo. Los casos sin identificadores o ausentes del padrón permanecen visibles para revisar. No se agregan usuarios al padrón a partir de soluciones.

Solo los vínculos Confirmados alimentan la ficha, el filtro y la comparación por ejecución. Los duplicados exactos se conservan pero se cuentan una vez. La aplicación muestra el criterio, los candidatos y la fila de origen. No tiene un mecanismo de confirmación manual: corregir la fuente y actualizar permite recalcular los vínculos.

El grupo ‘Con ejecución registrada’ considera cualquier fecha; no implica que la intervención preceda al consumo seleccionado. ‘Sin ejecución registrada’ no acredita ausencia de intervención. No se usa esta comparación como estimación causal.

## Integridad y faltantes

Claves maestras vacías o repetidas detienen la consulta. Mediciones de consumo con valor negativo/no numérico, período no interpretable o clave usuario-período repetida quedan excluidas y visibles en calidad. No se suman duplicados. Los consumos sin usuario también quedan fuera del universo. Un consumo cero válido se conserva; un dato faltante nunca se imputa como cero.

Todas las estadísticas de consumo usan únicamente mediciones de consumo **mayores o iguales a 100**, incluidos medias, medianas, percentiles, desvíos, totales y cantidad de usuarios con medición de consumo apta para estadísticas. El corte es por medición de consumo: un usuario puede participar en un período y quedar excluido en otro. Los usuarios siguen en el padrón y los valores menores a 100 se conservan en la ficha, identificados como excluidos de estadísticas.

En General, la torta de media de consumo cuenta una vez a cada usuario con al menos una medición apta dentro de la ventana seleccionada. La media individual se clasifica en tramos de 400 hasta 2.000 y un tramo final de 2.000 o más; las mediciones menores a 100 se excluyen antes de calcularla.

Los indicadores superiores de General muestran tanto la mediana como la media del último período consumido seleccionado, calculadas sobre las mediciones mayores o iguales a 100 de ese bimestre.

La mediana es la medida principal. La evolución separa **consumo** (mediana azul, media amarilla y banda P25–P75) de **cantidad de usuarios** (barras en un panel inferior con su propio eje). El cursor informa variación porcentual de la mediana y cobertura de usuarios; ya no incluye desvío estándar. La descarga CSV distingue explícitamente columnas de consumo y de usuarios e incluye los faltantes y valores menores a 100 excluidos. La composición observada puede cambiar entre períodos. Un período sin dato aparece como un hueco.

## Barrios: cobertura e incidencia

Fuente: [EdERSA - Base Barrios](https://docs.google.com/spreadsheets/d/1cPeG5cVJsd1DLEZ2BQ2UnnQSLalRcL6EMcyKwyV985Q/edit), pestaña **Listado barrios**. Se usan el identificador RENABAP, nombre, viviendas, departamento, localidad y atributos PASE; las columnas adicionales de la planilla no se publican.

El gráfico compara los mismos barrios en filas compartidas: a la izquierda, los usuarios registrados desglosados por tipo de consumo; en el centro, servicio registrado y viviendas estimadas sin medidor; y a la derecha, los usuarios por Situación de deuda. Los tres paneles van de 0 a 100%: consumo y deuda sobre usuarios registrados, y servicio sobre viviendas estimadas, usadas como aproximación de familias. Las etiquetas interiores muestran porcentajes y al final de cada fila se informa el total de Usuarios EdERSA del barrio para dar escala; las demás cantidades y denominadores se conservan en el cursor. En acceso al servicio, el amarillo representa servicio registrado y el azul la estimación sin medidor. La cobertura se limita al 100% cuando los usuarios superan la estimación. Se puede ordenar, en ambos sentidos, por casos a revisar, usuarios con deuda, porcentaje con servicio registrado, faltante de servicio estimado o usuarios registrados. El gráfico contiene todos los barrios; cuando hay más de 30, se recorre con una barra vertical dentro del gráfico. La tabla y su descarga CSV también incluyen todos los barrios de la selección. Al tocar una barra en cualquiera de los tres paneles se abre la ficha del barrio correspondiente; al entrar no hay una ficha seleccionada automáticamente. Las etiquetas muestran Nombre del barrio (ID) y debajo la localidad. El faltante de servicio es una estimación, no un relevamiento directo.

La sección incluye todos los barrios filtrados territorialmente, también los que no tienen usuarios registrados. La navegación sigue este orden: General, Ficha usuarios, Ficha hogares, Barrios, Comparar grupos, Intervenciones, Encuestas hogares y Fuente y metodología. El Tipo PASE vacío se muestra como **No es PASE**, por convención solicitada; se conserva tipo_pase_original y el campo PASE original.

- **Usuarios registrados:** Usua_ID distintos del padrón con RENABAP vinculado.
- **Consumidores con registro:** usuarios con una medición de consumo válida en el último bimestre disponible, incluidos los valores menores a 100.
- **Consumo bajo persistente:** menos de 100 durante al menos dos bimestres consecutivos (cuatro meses) que terminan en el último período disponible. Un período ausente o un valor de 100 o más corta la secuencia.
- **Sin consumo:** sin registros válidos en todo el historial disponible, según lo definido por el usuario. La falta de dato solo en el último bimestre se informa aparte y no alcanza este criterio.
- **Posibles colgados / casos a revisar:** unión sin duplicados de persistencia baja y ausencia de historial. Es una señal de los datos, no una constatación de conexión irregular.
- **Sin medidor estimado:** máximo(Viviendas Estimadas − usuarios registrados, 0) para cada barrio. La fuente contiene viviendas estimadas, no familias ni medidores observados. Se supone un usuario por vivienda. La brecha no se calcula restando solo los consumidores con lectura.
- **Mediana barrial:** último bimestre entre mediciones de consumo mayores o iguales a 100. La mediana conjunta se calcula sobre todos los usuarios elegibles seleccionados, no promediando medianas de barrios.

Las incidencias de posibles colgados usan usuarios registrados como denominador; las brechas de medición usan viviendas estimadas. Los barrios con cero usuarios no tienen una incidencia de usuarios calculable, pero sí pueden tener brecha estimada. Los usuarios sin barrio no se asignan por suposición. Se conservan los casos donde el padrón excede las viviendas estimadas para revisión. Se exportan indicadores barriales y los usuarios que cumplen el criterio.

Comparar grupos permite seleccionar hasta 12 categorías y usar las mismas dimensiones de los filtros de usuarios: departamento, localidad, barrio RENABAP, PASE, estado del suministro, situación de deuda, encuesta de hogar vinculada, programa, ejecución registrada, gas y disponibilidad de consumo ≥100. También conserva la categoría comercial como dimensión adicional. La sección compara la media del importe vencido de 60 días o más, muestra la evolución del consumo por mediana o media y contrasta sus distribuciones mediante cajas para un período elegido. La media de deuda se calcula solo entre usuarios con saldo positivo +60 y el cursor informa sus denominadores. También se muestra la diferencia absoluta y porcentual de mediana de consumo respecto a un grupo de referencia en cada período, con denominadores y cobertura. Los diagramas de caja no dibujan valores extremos individualmente, pero estos sí participan de los cálculos. La comparación es descriptiva y no estima impacto causal.

Paleta aplicada a partir de la referencia del usuario: azul EdERSA, amarillo y fondo claro.

## Extender la aplicación

La lógica general está en `model.py`, la preparación de encuestas en `surveys.py`, el relato visual en `characterization.py`, los vínculos territoriales en `interventions.py`, el gráfico de consumos en `charts.py`, las conexiones en `data_access.py` y la navegación en `app.py`. Para consolidar futuras visitas conviene incorporar un hogar_id estable. El mapa puede consumir esas mismas fuentes, sin depender de Streamlit.

## Verificación

```powershell
python -m pip install pytest
python -m pytest tests -q
```

Las pruebas del modelo usan casos con NIS compartido, consumos duplicados, ceros y faltantes. Las de interfaz recorren pantallas y filtros con la copia local. No prueban las credenciales online del equipo.

### Ficha individual: tendencia y estaciones

Gas figura en Caracterización disponible. La ficha conserva consumo actual, mediana y cantidad de registros. El historial incluye una tendencia lineal general por mínimos cuadrados, calculada con todos los consumos ≥100 del usuario, aunque estén fuera de la ventana visible. Requiere al menos dos períodos válidos y no extrapola más allá del historial apto. Es descriptiva y no ajusta por estacionalidad. Los puntos muestran los valores registrados. El invierno austral (21 de junio–20 de septiembre) usa banda blanca y copo discreto; el verano austral (21 de diciembre–20 de marzo), banda amarilla y sol discreto.

La parte superior de la ficha se organiza en tres filas: ubicación y estado del suministro; consumo mediano con mini tendencia, tipo de consumo y cantidad de mediciones; y situación de deuda, importe vencido de más de 60 días, porcentaje de deuda con 90 días o más y cantidad de comprobantes adeudados. El semáforo rojo de consumo comunica que la mediana o el último valor supera 1.000. En el historial, una línea en 100 aparece si hay mediciones inferiores y otra en 1.000 si hay mediciones críticas; los puntos se distinguen por color.

La encuesta residencial vinculada detalla personas, m², ambientes, hacinamiento crítico (>3 personas por ambiente), estado general, equipamiento con íconos según cantidades, agua caliente, materiales (techo exterior/interior, paredes y piso), tablero/disyuntor, puesta a tierra, cortes y seis problemas eléctricos. Las estufas a gas y leña muestran presencia sin inventar cantidades. La respuesta tablero completo se conserva como tal, sin inferir un número de disyuntores. El campo de techo interior se incorporó el 20/11/2026 mediante UUID, sin agregar ni reordenar encuestas del corte existente.

La encuesta vinculada se presenta en filas compactas (dato, valor e íconos, detalle).
