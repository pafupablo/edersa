const CONFIG = {
  outputTitle: 'EdERSA - salida publica automatica',
  users: ['1w08Lw657HzQ1WYzEAhXOpnjF-Fxyga3OeuDuwJxTUZ0', 'usuarios', 1],
  neighborhoods: ['1cPeG5cVJsd1DLEZ2BQ2UnnQSLalRcL6EMcyKwyV985Q', 'Listado barrios', 2],
  surveys: ['15ErlZXsZgrmHpKdeWLPDsgcI9A5AhqBjrUCFWmgAm5Q', 'Relevamiento Producción', 1],
  people: ['15ErlZXsZgrmHpKdeWLPDsgcI9A5AhqBjrUCFWmgAm5Q', 'grupo_personas', 1],
  documents: ['1kGmmnEMW7fPIz9YiQ9GfVklMoDEDjIgdgeruTbViQm4', 'Hoja 1', 1],
  debt: ['1kFvE89C1H5F1_huqDwjp1bvWMLMYpU6gadDSUIoDKJM', 'Hoja 1', 1],
  alta: ['16FNcv2-SC5rvNmORCR1PJVNpjJqmcEmjeuHP1ugdPMw', 'Usuarios alta', 1],
  receipts: ['16FNcv2-SC5rvNmORCR1PJVNpjJqmcEmjeuHP1ugdPMw', 'Hoja 2', 1],
};

const SURVEY_SAFE_FIELDS = [
  '_id','_uuid','_submission_time','start','end','barrio_nombre','manzana','lote','vivienda_n','terreno_tipo','edificacion_tipo','encuesta_responde','edificacion_propiedad','viviendas_cantidad','familias_cantidad','personas_cantidad','personas_mayores_edad_cantidad','personas_menores_edad_cantidad','numero_cliente_edersa','superficie_construida','ambientes_totales','ambientes_dormir','bano_hay','bano_descarga_agua','cocina_hay','vivienda_piso_material','vivienda_pared_material','vivienda_techo_exterior_material','vivienda_techo_interior_material','vivienda_techo_interior_material/Riesgo_de_derrumbe','vivienda_estado_general','vivienda_aberturas_filtraciones','vivienda_ventanas_material','pilar_hay','tablero_hay','puesta_tierra_hay','cortes_electricidad','tienen_cables_a_la_vista','existen_corto_circuitos_sobrecarga','falta_electricidad_en_algunas_partes_casa','principio_incendio_prob_electr','dano_electrodomestico_prob_electr','descarga_electrica_personas','estufa_gas','estufa_lena','aire_acondicionado_hay','aire_acondicionado_cantidad','calefactor_electrico_cantidad','energia_calefaccion_agua','energia_calefaccion_agua/Electricidad','energia_calefaccion_agua/Gas','energia_calefaccion_agua/Leña','energia_cocina','energia_cocina/Electricidad','energia_cocina/Gas','energia_cocina/Leña','termotanque_electrico_hay','termotanque_gas_hay','ducha_electrica','electrodependiente','acceso_servicios','acceso_servicios/Agua_de_red','acceso_servicios/Cloaca_pública','acceso_servicios/Gas_de_red','acceso_servicios/Red_eléctrica'
];
const PEOPLE_SAFE_FIELDS = ['genero','edad_encuesta','_submission__uuid','_submission__id','datos_encuestado_hay','nivel_educativo_alcanzado'];
const DEBT_FIELDS = ['usuario id','Estado','Plan de pago','Vdo 30 días','Vdo 30-60','Vdo 60-90','Vdo 90-120','Vdo 120-270','Vdo 270 días','Subtotal II'];

function setupAutomation() {
  const props = PropertiesService.getScriptProperties();
  let outputId = props.getProperty('OUTPUT_SPREADSHEET_ID');
  if (!outputId) {
    const output = SpreadsheetApp.create(CONFIG.outputTitle);
    outputId = output.getId();
    props.setProperty('OUTPUT_SPREADSHEET_ID', outputId);
    DriveApp.getFileById(outputId).setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  }
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'refreshAutomation').forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('refreshAutomation').timeBased().everyHours(1).create();
  refreshAutomation();
  console.log('SALIDA_PUBLICA=https://docs.google.com/spreadsheets/d/' + outputId + '/edit');
}

function refreshAutomation() {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const outputId = PropertiesService.getScriptProperties().getProperty('OUTPUT_SPREADSHEET_ID');
    if (!outputId) throw new Error('Ejecutá setupAutomation una vez.');
    const users = readSource(CONFIG.users);
    const neighborhoods = readSource(CONFIG.neighborhoods);
    const surveys = readSource(CONFIG.surveys);
    const people = readSource(CONFIG.people);
    const documents = readSource(CONFIG.documents);
    const links = buildSurveyLinks(surveys, people, documents, users, neighborhoods);
    const output = SpreadsheetApp.openById(outputId);
    writeTab(output, 'usuarios_alta', selectColumns(
      readSource(CONFIG.alta),
      ['Usua_ID','Alta'],
      {'Usua_ID': ['Id usuario','Usuario ID','usuario_id']}
    ));
    writeTab(output, 'deuda', selectColumns(
      readSource(CONFIG.debt),
      DEBT_FIELDS,
      {'Plan de pago': ['Tiene plan de pago','En plan de pago','Plan pago']}
    ));
    const receipts = readSourceOptional(CONFIG.receipts);
    if (receipts.length) writeTab(output, 'deuda_comprobantes', selectColumns(receipts, ['Id usuario','Comp deuda']));
    writeTab(output, 'encuestas', buildSurveyOutput(surveys));
    writeTab(output, 'personas', selectColumns(people, PEOPLE_SAFE_FIELDS));
    writeTab(output, 'survey_links', links);
    writeTab(output, 'actualizacion', [['clave','valor'],['actualizado_utc', new Date().toISOString()],['frecuencia','Cada hora'],['privacidad','La salida no contiene DNI, nombres, teléfonos, correos ni montos de ingresos o gastos']]);
  } finally {
    lock.releaseLock();
  }
}

function readSource(spec) {
  const sheet = SpreadsheetApp.openById(spec[0]).getSheetByName(spec[1]);
  if (!sheet) throw new Error('No existe la pestaña ' + spec[1]);
  const start = spec[2];
  const rows = sheet.getLastRow() - start + 1;
  return rows > 0 ? sheet.getRange(start, 1, rows, sheet.getLastColumn()).getValues() : [];
}

function readSourceOptional(spec) {
  const sheet = SpreadsheetApp.openById(spec[0]).getSheetByName(spec[1]);
  if (!sheet) return [];
  const start = spec[2];
  const rows = sheet.getLastRow() - start + 1;
  return rows > 0 ? sheet.getRange(start, 1, rows, sheet.getLastColumn()).getValues() : [];
}

function selectColumns(table, fields, aliases) {
  if (!table.length) return [fields];
  const positions = Object.fromEntries(table[0].map((h, i) => [String(h).trim(), i]));
  aliases = aliases || {};
  const sourcePosition = field => [field].concat(aliases[field] || [])
    .map(candidate => positions[candidate])
    .find(position => position !== undefined);
  const selected = fields.map(sourcePosition);
  return [fields].concat(table.slice(1).map(row => selected.map(position => position === undefined ? '' : row[position])));
}

function buildSurveyOutput(table) {
  const safe = selectColumns(table, SURVEY_SAFE_FIELDS);
  const rows = rowsAsObjects(table);
  safe[0].push('ingreso_riesgo', 'ingreso_metodo');
  rows.forEach((row, index) => {
    const result = incomeRisk(row);
    safe[index + 1].push(result[0], result[1]);
  });
  return safe;
}

function incomeRisk(row) {
  const adults = numericValue(row['personas_mayores_edad_cantidad']);
  const surveyedAdults = numericValue(row['personas_mayores_cantidad']);
  const income = numericValue(row['suma_ingresos_vivienda_calculo']);
  const expenses = numericValue(row['suma_gastos_vivienda_calculo']);
  if (adults !== null && adults > 0 && surveyedAdults !== null && surveyedAdults >= adults && income !== null && income > 0 && expenses !== null && expenses > 0) {
    if (income > expenses * 1.10) return ['Bajo', 'Calculado'];
    if (income < expenses * 0.90) return ['Alto', 'Calculado'];
    return ['Medio', 'Calculado'];
  }
  const declared = normalize(row['ahorro_familiar_hay']);
  if (declared.includes('no llego')) return ['Alto', 'Declarado'];
  if (declared.includes('no puedo ahorrar')) return ['Medio', 'Declarado'];
  if (declared.includes('puedo ahorrar')) return ['Bajo', 'Declarado'];
  return ['', ''];
}

function numericValue(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  let raw = text(value).replace(/\s/g, '').replace(/\$/g, '');
  if (!raw) return null;
  if (raw.includes(',') && raw.includes('.')) raw = raw.lastIndexOf(',') > raw.lastIndexOf('.') ? raw.replace(/\./g, '').replace(',', '.') : raw.replace(/,/g, '');
  else if (raw.includes(',')) raw = raw.replace(',', '.');
  const number = Number(raw);
  return Number.isFinite(number) ? number : null;
}

function writeTab(book, name, values) {
  let sheet = book.getSheetByName(name);
  if (!sheet) sheet = book.insertSheet(name);
  sheet.clearContents();
  if (!values.length) return;
  if (sheet.getMaxRows() < values.length) sheet.insertRowsAfter(sheet.getMaxRows(), values.length - sheet.getMaxRows());
  if (sheet.getMaxColumns() < values[0].length) sheet.insertColumnsAfter(sheet.getMaxColumns(), values[0].length - sheet.getMaxColumns());
  sheet.getRange(1, 1, values.length, values[0].length).setValues(values);
  sheet.setFrozenRows(1);
}

function buildSurveyLinks(surveys, people, documents, users, neighborhoods) {
  const u = rowsAsObjects(users), b = rowsAsObjects(neighborhoods), s = rowsAsObjects(surveys), p = rowsAsObjects(people), d = rowsAsObjects(documents);
  const usersById = new Map(), nisMap = new Map();
  u.forEach(row => {
    const id = text(row['Usua_ID']); if (!id) return;
    const user = {id, nis: numericId(row['NIS']), renabap: text(row['id_renabap por poligono'])};
    usersById.set(id, user);
    if (user.nis) addToSet(nisMap, user.nis, id);
  });
  const dniMap = new Map();
  d.forEach(row => {
    const id = text(row['Usua_ID']), dni = documentId(row['DOC N°']);
    if (normalize(row['DOC']) === 'dni' && dni && usersById.has(id)) addToSet(dniMap, dni, id);
  });
  const barrioNames = new Map(), validBarrios = new Set();
  b.forEach(row => {
    const id = text(row['id renabap']); if (!id) return;
    validBarrios.add(id); addToSet(barrioNames, normalize(row['nombre del barrio']), id);
  });
  const peopleDni = new Map();
  p.forEach(row => {
    const uuid = text(row['_submission__uuid']), dni = documentId(row['encuestado_dni']);
    if (uuid && dni) addToSet(peopleDni, uuid, dni);
  });
  const result = [['survey_uuid','usuario_id','vinculo_encuesta']];
  s.forEach(row => {
    const uuid = text(row['_uuid']); if (!uuid) return;
    const nis = numericId(row['numero_cliente_edersa']);
    const nisIds = new Set(nisMap.get(nis) || []);
    const surveyDnis = new Set(peopleDni.get(uuid) || []);
    const holder = documentId(row['titular_servicio_dni']); if (holder) surveyDnis.add(holder);
    const dniIds = new Set(); surveyDnis.forEach(dni => (dniMap.get(dni) || []).forEach(id => dniIds.add(id)));
    const common = new Set([...nisIds].filter(id => dniIds.has(id)));
    let candidate = '', state = '';
    if (common.size === 1) { candidate = [...common][0]; state = 'NIS y DNI confirmados'; }
    else if (nisIds.size && dniIds.size) state = common.size ? 'Identificadores ambiguos' : 'NIS y DNI en conflicto';
    else if (nisIds.size === 1) { candidate = [...nisIds][0]; state = 'NIS confirmado'; }
    else if (dniIds.size === 1) { candidate = [...dniIds][0]; state = 'DNI confirmado'; }
    else if (nisIds.size > 1) state = 'NIS ambiguo';
    else if (dniIds.size > 1) state = 'DNI ambiguo';
    else state = (!nis && !surveyDnis.size) ? 'Sin identificadores' : 'Sin coincidencia en el padrón';
    if (candidate) {
      const surveyBarrio = resolveBarrio(row['barrio_nombre'], barrioNames, validBarrios);
      const userBarrio = usersById.get(candidate).renabap;
      if (surveyBarrio && userBarrio && surveyBarrio !== userBarrio) { candidate = ''; state = 'Barrio diferente; revisar'; }
    }
    result.push([uuid, candidate, state]);
  });
  return result;
}

function rowsAsObjects(table) {
  if (!table.length) return [];
  const headers = table[0].map(h => String(h || '').trim());
  return table.slice(1).map(row => Object.fromEntries(headers.map((h, i) => [h, row[i]])));
}
function addToSet(map, key, value) { if (!map.has(key)) map.set(key, new Set()); map.get(key).add(value); }
function text(value) { return value === null || value === undefined ? '' : String(value).trim(); }
function numericId(value) { const digits = text(value).replace(/\D/g, ''); return digits.replace(/^0+/, ''); }
function documentId(value) { const digits = numericId(value); return digits.length >= 6 && digits.length <= 8 ? digits : ''; }
function normalize(value) { return text(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/_/g, ' ').replace(/\s+/g, ' ').trim(); }
function resolveBarrio(value, names, valid) {
  const label = text(value).replace(/_/g, ' '), match = label.match(/ID\s*:\s*(\d+)/i);
  if (match) return valid.has(match[1]) ? match[1] : '';
  const ids = names.get(normalize(label)); return ids && ids.size === 1 ? [...ids][0] : '';
}
