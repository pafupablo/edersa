# Actualización automática segura

`Code.gs` se instala en un proyecto privado de Google Apps Script. La función `setupAutomation` crea una planilla pública depurada, ejecuta la primera actualización y programa `refreshAutomation` cada hora.

La planilla pública contiene únicamente las columnas necesarias para Streamlit. El DNI se usa transitoriamente dentro de Apps Script para resolver `survey_uuid → Usua_ID` y nunca se escribe en la salida.

Después de instalarlo, el identificador informado como `SALIDA_PUBLICA` se configura en `automation.json` para que la aplicación lea las pestañas depuradas.

La fuente de Intervenciones no es accesible para la cuenta que ejecuta Apps Script. Hasta que el propietario la comparta con esa cuenta o la reemplace por una fuente accesible, Streamlit conserva esa única tabla desde `trial_snapshot.zip`.
