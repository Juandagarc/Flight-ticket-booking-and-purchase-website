# Iteración 4 · Comunicación e inteligencia

Alcance según el plan de iteraciones del documento de historias de usuario: **HU-029 a HU-033**.
Cada historia está en la API y en la web, y cada criterio de aceptación tiene al menos una prueba
automática. La confirmación del Product Owner queda pendiente de la revisión con el cliente.

## Resultado de las pruebas

| Suite | Herramienta | Pruebas de la iteración | Resultado |
| --- | --- | --- | --- |
| API (`apps/api/tests`) | pytest contra PostgreSQL 16 | 24 | todas pasan |
| Extremo a extremo (`apps/web/tests/e2e/iteracion3y4.spec.ts`) | Playwright | 4 escenarios | todos pasan |

Con esto el proyecto queda con 229 pruebas de la API, 37 unitarias de la web y 27 escenarios de
extremo a extremo.

## Decisiones

- **Perfil completo:** documento, nombres, apellidos, fecha y lugar de nacimiento, dirección de
  facturación, género y correo. Sin eso no se permite la suscripción.
- **Avisos:** al programarse un vuelo, cada suscriptor recibe un correo y una notificación en la
  aplicación (la campana del encabezado muestra cuántos avisos tiene sin leer).
- **Mensajería:** cada conversación tiene asunto, hilo e historial. La bandeja de la administración
  muestra primero lo que falta por responder; cualquier administrador puede responder. El root no
  atiende mensajes.
- **Recomendaciones:** se leen las búsquedas, reservas y compras del cliente. Se reconoce la duración
  preferida (menos o más de 3 horas), la región de destino (por ejemplo, el Caribe), si viaja en fin
  de semana o entre semana y los destinos que más busca. Un vuelo que va contra una preferencia clara
  no se recomienda. Sin histórico se recomiendan los más comprados. Cada recomendación dice su motivo
  y queda guardada en la tabla `recomendacion`.
- **Chatbot:** por reglas, sin modelo de lenguaje (RF-80). Entiende rutas por nombre de ciudad,
  fechas como «mañana», «este fin de semana» o «20 de diciembre», códigos de vuelo, y preguntas sobre
  recomendaciones, check-in, cancelaciones y promociones. El visitante se reconoce por una cookie de
  sesión y el cliente por su cuenta; cada uno tiene su conversación. Las búsquedas que hace un cliente
  por el chat también alimentan el recomendador.

## Trazabilidad: criterio de aceptación → prueba

### HU-029 · Suscripción a noticias (CU-15, pantalla 10)

| Criterio | Pruebas (`test_hu029_031_comunicacion.py`) |
| --- | --- |
| Solo un cliente con perfil completo se suscribe | `test_cliente_con_perfil_completo_se_suscribe`, `test_perfil_incompleto_no_se_suscribe`, `test_suscripcion_solo_para_clientes` |
| Al crearse un vuelo llegan el correo y la notificación | `test_al_crear_un_vuelo_el_suscriptor_recibe_correo_y_notificacion` · e2e «HU-029» |
| El cliente puede cancelar la suscripción | `test_cancelar_la_suscripcion_corta_los_avisos` |

### HU-030 · Mensajes a la administración (CU-18, pantalla 24)

| Criterio | Pruebas |
| --- | --- |
| Queda registrado con asunto, fecha y remitente | `test_mensaje_queda_registrado_con_asunto_fecha_y_remitente`, `test_cliente_solo_ve_sus_conversaciones` · e2e «HU-030 y HU-031» |
| La respuesta aparece en el mismo hilo | `test_bandeja_identifica_los_sin_responder_y_la_respuesta_queda_en_el_hilo` |
| Un mensaje vacío no se envía | `test_mensaje_vacio_no_se_envia` |

### HU-031 · Respuesta de mensajes (CU-19, pantalla 34)

| Criterio | Pruebas |
| --- | --- |
| La bandeja identifica los sin responder | `test_bandeja_identifica_los_sin_responder_…` · e2e |
| La respuesta queda en el hilo del cliente | ídem |
| El cliente la ve la próxima vez que entra | ídem (`sin_leer`) · e2e «Respuesta nueva» |
| Solo administradores | `test_root_no_atiende_mensajes` |

### HU-032 · Recomendaciones de vuelos (CU-42, pantalla 09)

| Criterio | Pruebas (`test_hu032_033_asistente.py`) |
| --- | --- |
| Sin histórico ve los más comprados | `test_sin_historico_ve_los_mas_comprados` |
| Quien viaja en fin de semana recibe vuelos de fin de semana | `test_quien_viaja_en_fin_de_semana_recibe_vuelos_de_fin_de_semana` |
| Los otros dos ejemplos del cliente | `test_quien_busca_vuelos_cortos_recibe_vuelos_cortos`, `test_quien_viaja_al_caribe_recibe_destinos_del_caribe` |
| Solo vuelos programados con sillas | `test_solo_vuelos_programados_con_sillas` · e2e «HU-032» |

### HU-033 · Chatbot del portal (CU-44, pantalla 07)

| Criterio | Pruebas |
| --- | --- |
| Con un visitante asiste búsquedas e invita a registrarse | `test_visitante_busca_y_lo_invita_a_registrarse` · e2e «HU-033» |
| Con un cliente lo lleva a la reserva de un vuelo encontrado | `test_cliente_va_a_la_reserva_de_un_vuelo_encontrado`, `test_cliente_recibe_recomendaciones_y_saludo_por_nombre` |
| Cada usuario tiene su propia conversación | `test_cada_usuario_tiene_su_propia_conversacion` |
| Interpretación | `test_entiende_fechas`, `test_vuelo_internacional_por_alias`, `test_mensaje_que_no_entiende`, `test_busqueda_del_cliente_alimenta_el_recomendador` |

## Pantallas nuevas

| Ruta | Pantalla |
| --- | --- |
| `/cliente` | Recomendados para ti |
| `/cliente/notificaciones` | Suscripción y avisos |
| `/cliente/mensajes` y `/cliente/mensajes/[id]` | Mensajes a la administración |
| `/admin/mensajes` y `/admin/mensajes/[id]` | Bandeja y respuesta |
| Todas (visitante y cliente) | Asistente flotante |
