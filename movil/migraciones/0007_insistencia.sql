-- v3.26: insistencia. Cuántas veces se volvió a avisar de la ocurrencia actual de una tarea («AAAA-MM-DD HH:MM#n»,
-- ver comun/insistencia.js). Como 'avisada', es de cada dispositivo: NO se sincroniza ni cambia 'actualizada'.
-- Si la tarea cambia de fecha (la pospusiste, pasó al día siguiente), el texto deja de coincidir y la cuenta vuelve a 0.
ALTER TABLE tareas ADD COLUMN reaviso TEXT;
