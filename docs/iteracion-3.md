# Iteración 3 · Check-in, sillas y operación de vuelos

Alcance según el plan de iteraciones del documento de historias de usuario: **HU-019 a HU-028**.
Cada historia está en la API y en la web, y cada criterio de aceptación tiene al menos una prueba
automática. La confirmación del Product Owner queda pendiente de la revisión con el cliente.

## Resultado de las pruebas

| Suite | Herramienta | Pruebas de la iteración | Resultado |
| --- | --- | --- | --- |
| API (`apps/api/tests`) | pytest contra PostgreSQL 16 | 50 | todas pasan |
| Extremo a extremo (`apps/web/tests/e2e/iteracion3y4.spec.ts`) | Playwright | 7 escenarios | todos pasan |
| Calidad | ruff, ESLint, `tsc --noEmit`, `next build` | — | sin errores |

## Decisiones

- **Cuándo se hace el check-in:** desde la compra hasta la salida del vuelo. Solo tiquetes de compras
  pagadas y de vuelos programados.
- **Check-in rápido:** con el código de reserva o el documento, más el apellido del viajero (así lo
  dice la observación de HU-019). Se aceptan los apellidos completos o solo el primero, sin importar
  tildes ni mayúsculas.
- **Check-in de la compra:** se hace por vuelo; en una ida y vuelta, cada tramo por separado. Si un
  viajero es usuario registrado, su nombre, correo, fecha de nacimiento y género se toman de su perfil.
- **Pasabordo:** PDF generado con fpdf2, adjunto al correo de cada viajero y descargable desde la web.
- **Cambio de silla:** una sola vez, antes del check-in, dentro de la misma clase y solo en compras
  pagadas.
- **Promociones:** porcentaje o valor fijo sobre la tarifa de una clase, con fecha inicial y final
  (en hora de Colombia). No puede haber dos promociones activas que se crucen en la misma clase. La
  promoción termina a más tardar con la salida del vuelo. Se agregó la columna `clase` a la tabla
  `promocion` (migración `0003`), porque la historia dice que aplica a una clase y el modelo E-R no la
  tenía.
- **Cancelación ordinaria:** la bloquean los tiquetes pagados. Las reservas sin pagar del vuelo se
  cancelan y se avisa por correo a sus dueños. La opción «no vendió ningún tiquete» queda registrada
  como `SIN_VENTAS`.
- **Fuerza mayor:** cada compra pagada del vuelo queda pendiente de decisión y su comprador recibe un
  correo. Si no decide antes de la fecha del vuelo cancelado, se le reembolsa el 100 %.
- **Reprogramación:** solo a vuelos posteriores de la misma ruta con sillas para todos los viajeros en
  su clase. En una ida y vuelta, la nueva ida debe llegar antes del regreso. Se crea una reserva nueva
  con otro código, el otro tramo pasa a ella tal cual y la original queda como `REPROGRAMADA`. Se
  conserva lo pagado.
- **Vuelos realizados:** un vuelo pasa a realizado cuando llega su hora de salida. Lo hace la misma
  tarea periódica que libera las reservas vencidas, y también se revisa antes de cada consulta.

## Trazabilidad: criterio de aceptación → prueba

### HU-019 · Check-in rápido (CU-38, pantalla 08)

| Criterio | Pruebas (`test_hu019_021_checkin.py`) |
| --- | --- |
| Con código o documento válidos se ven el vuelo y la silla | `test_con_codigo_y_apellido_muestra_vuelo_y_silla`, `test_con_documento_y_apellido`, `test_apellido_equivocado_o_reserva_sin_pagar_…`, `test_checkin_rapido_por_documento_solo_ve_vuelos_futuros` · e2e «HU-019» |
| Antes de confirmar puede cambiar la silla | `test_el_viajero_cambia_su_silla_desde_el_checkin_rapido` |
| Al confirmar, el pasabordo en PDF llega a su correo | `test_confirmar_envia_el_pasabordo_en_pdf`, `test_pasabordo_descargable_despues_del_checkin` · e2e |
| Después del check-in no hay cambio de silla | `test_no_se_cambia_a_ocupada_ni_a_otra_clase_ni_despues_del_checkin`, `test_no_se_repite_ni_se_hace_con_el_vuelo_ya_salido` |

### HU-020 · Check-in de la compra (CU-39, pantallas 20 y 22)

| Criterio | Pruebas |
| --- | --- |
| Se confirma para todos los viajeros en una sola acción | `test_quien_compro_hace_el_checkin_de_todos_en_una_accion`, `test_ida_y_vuelta_se_hace_por_tramo`, `test_solo_el_comprador` · e2e «HU-021 y HU-020» |
| Cada viajero recibe su pasabordo | `test_quien_compro_hace_el_checkin_…` |
| Ya no admiten cambio de silla | `test_quien_compro_hace_el_checkin_…` · e2e |
| Viajero registrado: datos autocompletados | `test_viajero_registrado_se_autocompleta_con_su_perfil` |

### HU-021 · Cambio de silla (CU-41, pantallas 13 y 21)

| Criterio | Pruebas |
| --- | --- |
| El mapa muestra ocupadas las reservadas o compradas | `test_mapa_marca_ocupadas_las_reservadas_o_compradas` |
| Un solo cambio por tiquete, aun antes del check-in | `test_solo_un_cambio_por_tiquete_aun_antes_del_checkin`, `test_reserva_sin_pagar_no_cambia_silla` |
| La anterior queda libre y la nueva ocupada | `test_cambio_libera_la_anterior_y_ocupa_la_nueva` · e2e |

### HU-022 · Promociones (CU-09, pantalla 29)

| Criterio | Pruebas (`test_hu022_promociones.py`) |
| --- | --- |
| El precio con promoción aplica solo a los cupos disponibles | `test_precio_con_promocion_solo_para_ventas_nuevas`, `test_valor_fijo` · e2e «HU-022» |
| Se publica en Noticias con el precio unitario | `test_se_publica_en_noticias_con_su_precio` |
| Fuera de la vigencia se cobra el precio normal | `test_fuera_de_vigencia_se_cobra_el_precio_normal`, `test_desactivar_retira_la_promocion`, `test_la_promocion_termina_con_la_salida_del_vuelo` |
| Validaciones y permisos | `test_validaciones`, `test_solo_administrador_y_vuelo_programado` |

### HU-023 · Cancelación ordinaria (CU-10, pantalla 30)

| Criterio | Pruebas (`test_hu023_026_operacion.py`) |
| --- | --- |
| Con tiquetes vendidos no se permite | `test_con_tiquetes_vendidos_no_procede_la_ordinaria` |
| El vuelo deja de aparecer en la búsqueda | `test_cancelacion_ordinaria_sin_ventas` · e2e «HU-023» |
| Queda registrada con su motivo | `test_cancelacion_ordinaria_sin_ventas`, `test_vuelo_sin_ventas_queda_registrado_como_tal` |
| Otros casos | `test_reservas_sin_pagar_se_cancelan_con_el_vuelo`, `test_vuelo_salido_no_se_cancela`, `test_cancelar_es_solo_del_administrador` |

### HU-024 · Cancelación por fuerza mayor (CU-11, pantalla 31)

| Criterio | Pruebas |
| --- | --- |
| Solo se ofrecen las causales activas | `test_solo_se_ofrecen_causales_activas` |
| Las compras quedan pendientes y se avisa a los compradores | `test_fuerza_mayor_deja_compras_pendientes_y_avisa` · e2e «HU-024, HU-027 y HU-028» |
| El vuelo queda cancelado y sin ventas nuevas | `test_fuerza_mayor_deja_compras_pendientes_y_avisa` |

### HU-025 · Causales de fuerza mayor (CU-12, pantalla 32)

| Criterio | Pruebas |
| --- | --- |
| Una causal nueva y activa aparece al cancelar | `test_causal_nueva_aparece_al_cancelar`, `test_causales_vienen_cargadas` · e2e «HU-025» |
| Desactivada deja de ofrecerse pero se conserva en lo registrado | `test_desactivada_se_conserva_en_las_cancelaciones` |
| No hay dos con el mismo nombre | `test_no_hay_dos_causales_con_el_mismo_nombre` |

### HU-026 · Vuelos realizados (CU-13, pantalla 33)

| Criterio | Pruebas |
| --- | --- |
| Al pasar la hora el vuelo queda realizado | `test_al_pasar_la_hora_el_vuelo_queda_realizado`, `test_tarea_periodica_marca_realizados` |
| Se filtran por fechas y ruta | `test_filtra_por_fechas_y_ruta` · e2e «HU-026» |
| No admite edición, cancelación ni ventas | `test_realizado_no_admite_edicion_cancelacion_ni_ventas` |

### HU-027 · Resolución ante un vuelo cancelado (CU-34, pantalla 19)

| Criterio | Pruebas (`test_hu027_028_afectaciones.py`) |
| --- | --- |
| La compra aparece pendiente con causal y fecha | `test_compra_afectada_aparece_pendiente_con_causal_y_fecha` · e2e |
| Reembolso del 100 % al monedero | `test_escoger_reembolso_abona_el_100`, `test_sin_decision_antes_de_la_fecha_se_reembolsa_solo` |
| Reprogramación lleva a escoger vuelo | `test_reprogramar_ofrece_vuelos_posteriores_de_la_ruta_con_sillas` · e2e |
| Otros casos | `test_compra_sin_afectacion_no_tiene_decision`, `test_checkin_bloqueado_en_vuelo_cancelado` |

### HU-028 · Reprogramación de compra (CU-35)

| Criterio | Pruebas |
| --- | --- |
| Solo vuelos posteriores con sillas para todos | `test_reprogramar_ofrece_vuelos_…`, `test_vuelo_fuera_de_las_opciones_se_rechaza`, `test_ida_y_vuelta_conserva_el_tramo_no_cancelado` |
| Nuevo código por correo a los viajeros | `test_reprogramar_traslada_la_compra_con_nuevo_codigo` · e2e |
| La compra original queda reprogramada | `test_reprogramar_traslada_la_compra_con_nuevo_codigo` |

## Pantallas nuevas

| Ruta | Pantalla |
| --- | --- |
| `/checkin` | Check-in rápido sin sesión, con mapa de sillas y descarga del pasabordo |
| `/cliente/reservas/[codigo]` | Check-in de todos, cambio de silla, pasabordo y decisión ante un vuelo cancelado |
| `/cliente/reservas/[codigo]/silla/[tiquete]` | Mapa del avión para cambiar la silla |
| `/cliente/reservas/[codigo]/reprogramar` | Vuelos para reprogramar |
| `/admin/vuelos/[codigo]` | Promociones y cancelación (ordinaria o por fuerza mayor) |
| `/admin/vuelos/realizados` | Vuelos realizados con filtros |
| `/admin/causales` | Causales de fuerza mayor |
