# Reconocer no es medir: qué puede y qué no puede decidir un modelo de visión-lenguaje pequeño en un dron

**Jorge Enrique Nicolau**  
Universidad Austral

**Ezequiel Nuske**  
Universidad Austral

*Versión resumida de la tesis de maestría «Navegación Autónoma de Drones en Entornos Urbanos Simulados con Visión Monocular», dirigida por Rodrigo Del Rosso y Ezequiel Nuske. El [informe completo](https://jorgenicolau.ar/dronelm/informe/00-COVER.html), el [código](https://github.com/georgsmeinung/dronelm) y los [datos](https://bit.ly/dlm-data) son públicos.*

## Resumen

Se evaluó en simulación si un modelo de visión-lenguaje (VLM) pequeño, ejecutado a bordo, puede decidir por dónde vuela un dron que solo tiene una cámara, y si una arquitectura con una capa deliberativa vuela mejor que alternativas más simples. La primera pregunta se midió fuera de vuelo, contra la profundidad exacta del simulador; la segunda, con 210 vuelos en seis escenarios y comparaciones fijadas antes de tener los datos.

El VLM de 1.6 B de parámetros no distinguió los sectores libres de los bloqueados (AUC 0.53, casi el azar). Una red de profundidad monocular de 25 M de parámetros sí lo hizo sobre las mismas imágenes (AUC 0.84), en una décima parte del tiempo. El mismo VLM mostró señal cuando se le pidió reconocer qué hay en recortes de un mapa cenital (AUC 0.81). En vuelo, la arquitectura de dos lazos tardó entre 1.4 y 2 veces lo que un control reactivo en rutas libres, sin completar más misiones. Con la ruta obstruida, el control reactivo no completó ninguna de 20 misiones en dos de los tres escenarios, mientras que una máquina de estados sin profundidad ni deliberación completó 18 de 20: lo que separa a los dos es poder evadir y salir de un bloqueo. La ventaja de la capa deliberativa sobre la máquina de estados no quedó demostrada. Las fallas más difíciles de diagnosticar estuvieron en las interfaces entre componentes: ninguna produjo un error visible, y mientras existieron ocultaron que el modelo no discriminaba.

**Palabras clave:** drones autónomos, visión monocular, modelos de visión-lenguaje, profundidad monocular, flujo óptico, evaluación experimental, simulación.

## Abstract

We evaluate in simulation whether a small vision-language model (VLM) running on board can decide where a single-camera drone should fly, and whether an architecture with a deliberative layer flies better than simpler alternatives. The first question was measured offline against the simulator's exact depth; the second, with 210 flights over six scenarios and comparisons fixed before the data were collected. The 1.6 B-parameter VLM did not separate clear from blocked sectors (AUC 0.53, near chance). A 25 M-parameter monocular depth network did so on the same images (AUC 0.84) in a tenth of the time. The same VLM did carry signal when asked to recognize what appears in patches of an overhead map (AUC 0.81). In flight, the two-loop architecture took 1.4 to 2 times as long as a reactive controller on clear routes, without completing more missions. On obstructed routes, the reactive controller completed none of 20 missions in two of three scenarios, while a state machine with neither depth nor deliberation completed 18 of 20: what separates them is the ability to avoid obstacles and get out of a stall. The advantage of the deliberative layer over the state machine was not established. The hardest failures to diagnose lay in the interfaces between components: none raised a visible error, and while they lasted they hid the fact that the model did not discriminate.

## 1. La pregunta

Los modelos de lenguaje ya se usan como capa de razonamiento de robots, incluidos drones simulados ([Vemprala et al., 2023](#ref-vemprala-2023)). La idea es atractiva: una máquina de estados solo conoce los umbrales con que fue programada, mientras que un modelo que mira la escena podría interpretar una situación que nadie anticipó. Pero la mayoría de los modelos que muestran esa capacidad son grandes y corren en servidores. Un dron que vuela entre edificios, sin enlace confiable y con poco presupuesto, necesita algo que entre en su propia computadora.

La investigación reciente avanza sobre todo por el otro extremo. Hay modelos que van de la imagen a la acción ([Sun et al., 2026](#ref-sun-2026)) o que siguen instrucciones en lenguaje natural ([Saxena et al., 2025](#ref-saxena-2025)), y una revisión del área concluye que el despliegue depende de interfaces verificables entre lo que el modelo dice y lo que el dron hace ([Tian et al., 2025](#ref-tian-2025)). Aquí no se propone un modelo nuevo: se mide qué aporta uno pequeño y qué falla al integrarlo.

Este trabajo parte de ese caso restringido, el de la computadora de a bordo. El dron tiene una cámara RGB frontal y su telemetría; no tiene LiDAR ni sensor de profundidad. Todo el cómputo entra en una GPU de consumo de 8 GB, que además comparte con el simulador. Con esas condiciones se hacen dos preguntas:

1. **¿Puede un VLM pequeño, a bordo y sin entrenamiento específico, decir hacia dónde se puede volar?**
2. **¿Vuela mejor una arquitectura con una capa deliberativa que una máquina de estados o un control puramente reactivo?**

Las dos se responden por separado y con instrumentos distintos. Es la decisión metodológica que más pesó en el resultado: si el modelo se hubiera evaluado solo en vuelo, un mal desempeño se habría confundido con problemas del control, y uno bueno, con la ayuda de las reglas que lo rodean.

Los hallazgos son siete (Tabla 1).

*Tabla 1. Hallazgos y sección donde se desarrollan.*

| # | Hallazgo | Sección |
|---|---|---|
| 1 | El VLM no distingue lo libre de lo bloqueado; una red de profundidad 64 veces más chica sí | [3](#3-el-vlm-no-ve-la-distancia) |
| 2 | El mismo VLM tiene señal cuando la pregunta es de reconocimiento y no de distancia | [4](#4-reconocer-si-medir-no) |
| 3 | En ruta libre, deliberar cuesta tiempo, y el costo no viene de esperar al modelo | [5](#5-en-ruta-libre-deliberar-solo-cuesta) |
| 4 | Con obstáculos, lo que completa la misión es evadir y poder salir de un bloqueo | [6](#6-con-obstaculos-lo-que-importa-es-poder-salir) |
| 5 | La ventaja de la capa deliberativa sobre una máquina de estados no está demostrada | [7](#7-la-ventaja-de-deliberar-no-esta-demostrada) |
| 6 | Una percepción validada con AUC 0.96 en escenarios guiados apenas superó al azar en vuelo | [8](#8-lo-que-se-valida-en-tierra-puede-no-volar) |
| 7 | Las fallas más costosas fueron silenciosas y estuvieron en las interfaces | [9](#9-las-fallas-que-no-avisan) |

## 2. Cómo se midió

### 2.1 El sistema

El sistema pone cada modelo donde su demora es tolerable (Figura 1).

![Esquema del sistema: el VLM planifica la ruta en tierra; a bordo, un lazo rápido basado en flujo óptico comanda velocidades y un lazo lento basado en profundidad estimada propone sub-metas](fig/fig1_sistema.svg)

*Figura 1. Configuración evaluada en vuelo. El VLM trabaja solo antes de despegar. A bordo, el lazo rápido es el único que mueve al dron.*

**En tierra**, el operador marca los puntos de paso (*waypoints*) y el VLM ajusta la ruta entre ellos sobre un mapa cenital, una sola vez por misión.

**A bordo hay dos lazos.** El rápido repite cada 200 ms, aproximadamente, el ciclo de mirar, decidir y mover. Estima los obstáculos con flujo óptico, es decir, con el desplazamiento aparente de cada punto de la imagen entre dos fotogramas. A ese flujo le resta la parte que produce el giro del dron, que no informa nada sobre la distancia ([Longuet-Higgins y Prazdny, 1980](#ref-longuet-higgins-1980)), y con el resto calcula el tiempo a colisión (TTC): cuánto falta para chocar si nada cambia ([Lee, 1976](#ref-lee-1976)). No usa redes neuronales.

El lento corre en otro hilo. Toma un fotograma, lo divide en una grilla de 3×3 sectores y juzga en cuáles se puede avanzar 15 m. Si el camino directo está tapado, propone una sub-meta: un punto intermedio en coordenadas del mundo, calculado con la posición que tenía el dron al tomar la imagen, de modo que siga siendo válido aunque el dron se haya movido. Es el esquema clásico de un controlador reactivo con una capa deliberativa encima ([Gat, 1998](#ref-gat-1998)).

La fuente del lazo lento es intercambiable. El diseño original usaba el VLM; la configuración que voló usa una red de profundidad, por lo que se muestra en la sección 3. **En los 210 vuelos ningún modelo de lenguaje decide a bordo.**

### 2.2 El banco de prueba

El banco responde la primera pregunta sin volar. Toma imágenes de vuelos anteriores, le hace a cada fuente la misma pregunta que le haría el lazo lento y compara la respuesta con una etiqueta de referencia: un sector está libre si la profundidad del simulador, en su percentil 5, es de 15 m o más. El sistema nunca lee esa profundidad en vuelo; solo se usa para evaluar.

Una fuente pasa si su exactitud balanceada, el promedio de aciertos en cada clase, es de al menos 65 % y su intervalo de confianza del 95 % queda por encima del azar. Como medida complementaria se informa el AUC: la probabilidad de que la fuente le dé mayor puntaje a un sector libre que a uno bloqueado, elegidos al azar ([Fawcett, 2006](#ref-fawcett-2006)). Un AUC de 0.5 equivale a tirar una moneda.

El VLM es LFM2.5-VL-1.6B, cuantizado a 4 bits y usado sin ajuste previo (*zero-shot*). Se eligió porque entra en la memoria que deja libre el simulador y responde en menos de un segundo; la alternativa que también entraba, Qwen2.5-VL-3B, tardaba entre 10 y 12 s por consulta con imagen. La red de profundidad es Depth Anything V2 en su variante métrica pequeña ([Yang et al., 2024](#ref-yang-2024)).

### 2.3 Los vuelos

Los vuelos responden la segunda pregunta. Se hicieron en Cosys-AirSim ([Jansen et al., 2023](#ref-jansen-2023)), un simulador de vehículos que corre sobre Unreal Engine 5.5: el motor gráfico genera la imagen de la cámara frontal (1080×720 píxeles, 90° de campo visual) y el simulador calcula la física de un multirotor. Los tres entornos tienen dificultad creciente. **MiniSim** es un plano liso, sin ningún objeto. **TownSim**, armado con el paquete Downtown West, es un pueblo de calles de ancho variable, fachadas y arboledas densas, cuyas copas dejan ver a través y confunden al flujo óptico. **CitySim**, basado en Sample City, de Epic Games, es una cuadrícula de manzanas con edificios de 50 a 100 m que forman cañones urbanos. La calidad gráfica se redujo para dejarles memoria a los modelos, pero se conservaron las sombras, porque el flujo óptico necesita su textura. Es un mundo idealizado: sin viento, sin ruido en los sensores y sin obstáculos móviles.

Hay tres escenarios de control, con la ruta libre, y tres con obstrucción (Tabla 2).

*Tabla 2. Escenarios. Los tres primeros son los controles.*

| Escenario | Entorno | Qué prueba | Ruta |
|---|---|---|---:|
| Plano libre | MiniSim | Costo puro de cada brazo | 181 m |
| Ciudad libre | CitySim | Costo en una ruta intermedia | 421 m |
| Pueblo libre | TownSim | Costo en una ruta larga | 598 m |
| Corredor arbolado | TownSim | Vegetación sobre la ruta | 343 m |
| Bloqueo frontal | TownSim | Una fachada continua de frente | 350 m |
| Rodeo de manzanas | CitySim | Elegir por qué calle rodear | 391 m |

Se comparan cuatro formas de decidir, o brazos. Todas comparten la cámara, la percepción por flujo óptico y la traducción a velocidades:

- **`depth2loop`**: los dos lazos completos. Si el dron se traba, gira para mirar en cuatro rumbos y la red de profundidad elige una salida.
- **`fsm:depth`**: una máquina de estados con umbrales fijos, sin capa deliberativa, que ante un bloqueo usa ese mismo barrido.
- **`fsm:blind`**: la misma máquina de estados, con un escape ciego: ante un bloqueo sube, sin mirar. Solo vuela en los escenarios con obstrucción.
- **`reactive`**: va hacia el siguiente punto de paso. No evade ni sabe salir de un bloqueo. Es la cota inferior.

Cada combinación se repitió 10 veces. Con cinco repeticiones, la prueba estadística usada no puede dar un p menor que 0.0079, y ninguna comparación habría superado la corrección por comparaciones múltiples aunque un brazo ganara siempre.

En los controles se compara el tiempo de las misiones completadas. En los escenarios con obstrucción se compara el SPL, que combina el éxito con la eficiencia del recorrido: vale 0 si el dron no llega y se acerca a 1 cuanto más se parece su camino al de referencia ([Anderson et al., 2018](#ref-anderson-2018)). Las 18 comparaciones principales, sus métricas y los resultados esperados se fijaron antes de tener los datos. Se analizan con una prueba de permutación exacta y corrección de Bonferroni (α ≈ 0.0028), y se informa el δ de Cliff ([Cliff, 1993](#ref-cliff-1993)): +1 significa que toda corrida del primer brazo superó a toda corrida del segundo; 0, que ninguno domina. Ninguna de las 210 corridas se descartó.

## 3. El VLM no ve la distancia

Se le preguntó al VLM, sobre 120 fotogramas, cuáles de los nueve sectores estaban libres a 15 m. Son 1080 juicios. **La exactitud balanceada fue del 53 % [50–55 %] y el AUC, de 0.53.** Los demás formatos no anduvieron mejor: de ocho preguntas evaluadas, ninguna pasó el criterio y tres recibieron siempre la misma respuesta. A «¿se puede volar recto 15 m?», por ejemplo, contestó que sí en las 120 imágenes.

El modelo no falla al azar, sino de una manera reconocible:

- **Es optimista.** Declara libre el 82 % de los sectores, cuando lo está el 56 %. De los sectores realmente bloqueados, detecta el 21 %.
- **Contesta por posición.** Las filas de arriba y de abajo de la grilla salieron libres en todas las imágenes. En la del medio, la respuesta depende más de la columna que de la escena.

Un sistema que usara estas respuestas para elegir un rodeo elegiría según el lugar que ocupa cada celda en la grilla, y no según lo que hay delante del dron.

![AUC de cada fuente: en la pregunta de distancia, la profundidad estimada llega a 0.84 y el VLM queda entre 0.53 y 0.62; en la de rutas sobre el mapa, el VLM llega a 0.81](fig/fig2_auc.svg)

*Figura 2. El mismo VLM en dos tareas. En la de distancia, las cuatro fuentes juzgan los mismos sectores con la misma etiqueta. La tarea del mapa usa otra etiqueta y otra muestra, de modo que su AUC no se compara punto a punto con los de arriba.*

### 3.1 La respuesta estaba en la imagen

Un AUC de 0.53 admite otra explicación: que la pregunta no se pueda contestar con una sola imagen. No es así. Con los mismos 1080 sectores y la misma etiqueta, la profundidad estimada alcanzó una **exactitud balanceada del 76 % [73–81 %] y un AUC de 0.84**. En la muestra completa de 625 fotogramas el resultado se mantiene (75 % y 0.83).

La diferencia de costo va en el mismo sentido. La red de profundidad tiene unos 25 M de parámetros, contra 1600 M del VLM, y contestó en 82 ms contra 880 ms. Además, sus errores son prudentes: de los sectores que marca como libres, solo el 2 % tiene un obstáculo a menos de 5 m.

La segmentación semántica, que etiqueta cada píxel como edificio, árbol o cielo, tampoco sirvió (AUC 0.50). Es un resultado coherente con el del VLM: saber *qué* hay no dice *a qué distancia* está. Por eso tampoco alcanzó con cambiarle la pregunta al VLM para que juzgara región por región, con lo que llegó a 0.62.

Hay una salvedad a favor del VLM. La regla aplicada a la red usa el mismo estadístico con que se construyó la etiqueta, el percentil 5 de la profundidad, así que está hecha a medida de la pregunta. Pero esa es justamente la ventaja práctica de una herramienta específica: produce la magnitud que el control necesita.

### 3.2 Alcance

El resultado vale para un modelo, en una cuantización, sin ajuste y sobre imágenes sintéticas de una ciudad. No demuestra que ningún VLM pequeño pueda hacerlo. Sí muestra que un modelo que entra en el presupuesto de un dron, y que responde con un formato impecable, puede no estar mirando la escena, y que esto no se nota sin una etiqueta contra la cual comparar.

## 4. Reconocer sí, medir no

En una ciudad, la recta entre dos puntos de paso suele cruzar una manzana. Desde la cámara eso se descubre al llegar; en un mapa cenital se ve antes de despegar. Y vista desde arriba, la pregunta deja de ser de distancia: hay que reconocer si una línea pasa por la calle o por encima de los edificios.

El primer intento fue mostrarle al modelo la ruta completa dibujada sobre el mapa. No funcionó: la respuesta cambiaba con la redacción de la pregunta y no con la imagen. Lo que funcionó fue **dividir el problema en preguntas de reconocimiento**. Para cada tramo, el código genera rutas candidatas sin mirar el mapa: la recta, dos en L y desvíos paralelos a 25 y 50 m. Cada 8 m de cada candidata se recorta el mapa y se le pregunta al VLM qué hay en el recorte: calle, edificio, árboles, estacionamiento o autopista elevada. La ruta se puntúa con la probabilidad media de que sea transitable y gana la de mayor puntaje. El modelo reconoce; el código arma las opciones y suma.

Con este método, el puntaje separó las rutas libres de las bloqueadas con un **AUC de 0.81**, sobre 59 candidatas de 11 tramos. Es la única tarea del sistema en la que el VLM aportó una señal medible.

### 4.1 Tener señal no es lo mismo que mejorar el plan

El AUC no debe leerse como un beneficio demostrado, por dos razones.

La primera es la muestra. Las candidatas de un mismo tramo comparten el mapa y los extremos, así que la muestra efectiva se parece más a 11 que a 59, y el valor no tiene un intervalo confiable.

La segunda es más importante. La ruta elegida resultó libre en 10 de los 11 tramos, **los mismos que si se hubiera elegido siempre la recta**. El plan corrigió el único tramo cuya recta estaba bloqueada, pero en otro tramo eligió un desvío bloqueado cuando la recta estaba libre. En este banco, el saldo es cero. Lo que se puede afirmar es que el modelo tiene información útil sobre el mapa, no que el planificador, tal como está, sea mejor que volar derecho.

El tramo que corrigió pertenece al rodeo de manzanas. En ese escenario, con el plan cargado, hasta el control reactivo completó las 10 misiones, algo que no logró en ninguno de los otros dos con obstrucción. Es un indicio de cuánto puede valer resolver un obstáculo antes de despegar. No es una prueba, porque el escenario no se voló sin plan.

## 5. En ruta libre, deliberar solo cuesta

Con la ruta despejada no hay nada que decidir, y cualquier demora es costo puro. Los tres controles miden ese costo (Tabla 3).

*Tabla 3. Tiempo de misión en ruta libre. Medianas de las misiones completadas.*

| Escenario | Ruta | `reactive` | `depth2loop` | Razón | Diferencia |
|---|---:|---:|---:|---:|---:|
| Plano libre | 181 m | 85 s | 165 s | 1.95 | 80 s |
| Ciudad libre | 421 m | 192 s | 286 s | 1.49 | 94 s |
| Pueblo libre | 598 m | 273 s | 380 s | 1.39 | 107 s |

**`depth2loop` tardó entre 1.4 y 2 veces lo que `reactive`, sin completar más misiones**: 29 de 30 contra 30 de 30. Tampoco voló más lejos de las estructuras. Las tres diferencias son significativas y la separación es total: su corrida más rápida fue más lenta que la más lenta de `reactive`.

La hipótesis previa decía que ese costo sería casi fijo por misión, y no un porcentaje. Los datos son compatibles: entre el escenario más corto y el más largo la ruta se multiplica por 3.3 y la diferencia de tiempo, solo por 1.3. Si el patrón se sostiene, el costo pesa mucho en misiones cortas y se diluye en las largas. Con un solo escenario por entorno, que además difieren en algo más que la longitud, esto es una descripción y no una ley.

### 5.1 La predicción acertó por el motivo equivocado

La hipótesis también proponía una causa: la cantidad de consultas multiplicada por lo que tarda cada una. **Esa parte resultó falsa.** La red contesta en 104 a 125 ms desde su propio hilo y el dron nunca se detiene a esperarla.

El tiempo se va en dos lugares. Uno son las sub-metas que la capa propone aunque la ruta esté libre: en el plano vacío, donde no hay obstáculos, desvió al dron en el 27 % de las consultas y el recorrido fue un 17 % más largo. El otro es un regulador que baja la velocidad cuando falta evidencia visual o después de una maniobra, y que estuvo activo en el 27 al 43 % de los ciclos. El diseño no permite repartir el costo entre ambos.

Para abaratar esta arquitectura no sirve acelerar el modelo. Hay que decidir mejor cuándo desviar y cuándo frenar.

## 6. Con obstáculos, lo que importa es poder salir

La Tabla 4 muestra quién llega cuando la ruta está obstruida.

*Tabla 4. Misiones completadas, de 10, en los escenarios con obstrucción.*

| Escenario | `depth2loop` | `fsm:depth` | `fsm:blind` | `reactive` |
|---|---:|---:|---:|---:|
| Corredor arbolado | 9 | 9 | 9 | **0** |
| Bloqueo frontal | 5 | 8 | 9 | **0** |
| Rodeo de manzanas | 10 | 9 | 5 | 10 |

En el corredor arbolado y en el bloqueo frontal, `reactive` se trabó en las 20 corridas y agotó los 20 minutos de tope. Los otros tres brazos completaron entre 5 y 9 de cada 10. Es el resultado más firme del trabajo.

Sería fácil atribuirlo a la deliberación o a la profundidad, pero la columna de `fsm:blind` lo impide. **Ese brazo no tiene capa deliberativa ni usa la profundidad en ninguna decisión, y completó 18 de esas 20 misiones.** Cuando se traba, sube sin mirar.

La comparación directa apunta en la misma dirección. Entre las dos máquinas de estados, que solo difieren en cómo salen de un bloqueo, la que mira con profundidad no fue mejor en estos dos escenarios: el δ sobre SPL fue de −0.49 y −0.40, a favor de la ciega, aunque sin significancia estadística.

Lo que comparten los tres brazos que llegan, y le falta al que no, es evadir con el flujo óptico y **tener alguna forma de salir de un bloqueo, aunque sea rudimentaria**. El experimento no separa cuánto aporta cada una de esas dos capacidades.

El rodeo de manzanas matiza la conclusión. Entre edificios de 50 a 100 m, subir ya no despeja el obstáculo, y `fsm:blind` cayó a 5 de 10 contra 9 de 10 de la versión con profundidad. La diferencia no es significativa, pero va en el sentido esperable: un escape ciego sirve mientras el entorno perdone.

### 6.1 «Cero colisiones» no quiere decir vuelo seguro

El simulador no registró ninguna colisión en los 210 vuelos. Pero su detector no ve el roce con el follaje ni al dron apoyado en una cornisa. De las 23 misiones que fallaron en los brazos con evasión, **21 terminaron con el dron apoyado o incrustado en la geometría**, y en los escenarios con vegetación y fachadas la distancia mínima bajó a entre 10 y 25 cm.

La seguridad de este sistema, entonces, no está medida. Se informa así porque el indicador, solo, llevaría a la conclusión contraria.

## 7. La ventaja de deliberar no está demostrada

La hipótesis central era que, con la ruta obstruida, `depth2loop` superaría a la máquina de estados. La Figura 3 muestra las nueve comparaciones planificadas.

![Nueve comparaciones de SPL con obstrucción: tres son significativas, las tres a favor de depth2loop; en el bloqueo frontal los intervalos cruzan el cero](fig/fig3_forest.svg)

*Figura 3. δ de Cliff sobre SPL, con intervalo bootstrap del 95 %. Diez corridas por brazo. Tres comparaciones son significativas: `depth2loop` contra `fsm:depth` en el corredor arbolado y contra las dos máquinas de estados en el rodeo de manzanas.*

A primera vista la hipótesis se cumple en dos de tres escenarios: `depth2loop` supera a `fsm:depth` en el corredor arbolado (δ = +0.81) y a las dos máquinas de estados en el rodeo de manzanas (δ = +1.00). Ninguna máquina de estados le gana en ningún caso. Sin embargo, **la ventaja no se le puede atribuir a la capa deliberativa**, por cuatro motivos:

1. **El rival estaba debilitado.** Al analizar los vuelos aparecieron dos defectos en la implementación de la máquina de estados. Contaba el ascenso inicial como falta de avance, se declaraba bloqueada apenas despegaba y salía en otra dirección. Y por encima de 30 m, cada intento de escapar hacia arriba se convertía en un giro que la sacaba de la ruta. Los dos la hacen más lenta y más propensa a fallar, y los datos no permiten estimar cuánto. Toda comparación contra ella está sesgada a favor de `depth2loop`.
2. **Donde más debía ayudar, no ayudó.** El bloqueo frontal era el caso más claro para un rodeo inteligente. Ahí no hubo diferencia en SPL, y `depth2loop` completó 5 misiones de 10, menos que las dos máquinas de estados.
3. **En el rodeo de manzanas, el bloqueo ya estaba resuelto.** El plan de ruta, común a todos los brazos, rodeaba el único tramo tapado, al punto de que `reactive` completó las 10 misiones.
4. **Falta la comparación decisiva.** Ningún brazo vuela `depth2loop` sin su capa deliberativa. Ese brazo tiene además otras reglas que la máquina de estados no tiene, como reaccionar cuando el acelerómetro detecta un contacto. No se puede separar lo que aporta cada parte.

### 7.1 Qué hicieron las sub-metas

Hay una medición más directa: cuánto avanza el dron hacia su destino en los 20 s siguientes a cada respuesta de la capa (Tabla 5).

*Tabla 5. Avance hacia el destino a los 20 s de cada respuesta.*

| Escenario | Tras una sub-meta | Tras «el camino directo está libre» |
|---|---:|---:|
| Corredor arbolado | 20.3 m | 14.1 m |
| Bloqueo frontal | 12.0 m | 15.7 m |
| Rodeo de manzanas | 18.5 m | 19.0 m |

La capa no responde siempre lo mismo: con obstrucción declaró libre el camino directo en dos tercios a tres cuartos de las consultas, y propuso desvíos en casi todo el resto. Pero esos desvíos solo se asocian a más avance en el corredor arbolado. En el bloqueo frontal, a menos. La comparación no es justa con la capa, porque las sub-metas aparecen precisamente donde el camino está tapado. No alcanza para decir que la capa ayude.

Tampoco se confirmó la tercera hipótesis, según la cual el efecto de deliberar frente a la máquina de estados cambiaría de signo: perjudicial en ruta libre y favorable con obstáculos. `depth2loop` ganó o empató en los seis escenarios, también en los libres, donde se esperaba que perdiera. El motivo más probable son, otra vez, los defectos del rival.

La conclusión correcta no es que deliberar sea inútil, sino que **este experimento no permite saberlo**. Conviene notar que un análisis menos cuidadoso habría informado lo contrario: dos escenarios de tres, efectos grandes y p corregidos de hasta 0.0002.

## 8. Lo que se valida en tierra puede no volar

El estimador de tiempo a colisión se validó antes de los vuelos, en tres recorridos guiados: una aproximación a una fachada, un tramo entre edificios y giros en el lugar. Para detectar una colisión a menos de 1, 2 o 3 segundos, el AUC fue de **0.96 a 0.97**, aunque bajó a entre 0.85 y 0.93 en la aproximación frontal, el caso más peligroso.

Esa validación ya dejaba una enseñanza. La correlación lineal entre el tiempo estimado y el real era nula (Pearson −0.03), mientras que la de orden era moderada (Spearman 0.53). El estimador **ordena el riesgo, pero no lo cronometra**: sabe que un sector es más peligroso que otro, no que faltan 3.2 segundos. Para decidir cuándo evadir alcanza con el orden, siempre que los umbrales se fijen con datos y no se lean como segundos.

En vuelo, la historia fue otra. Se comparó lo que el sistema creía ver con la distancia real en 11 642 instantes de los vuelos de `depth2loop`. Con un obstáculo a menos de 5 m, el sector central figuraba bloqueado el 23 % de las veces. **Sin obstáculo, el 17 %.** La percepción que en tierra parecía casi perfecta distinguía en el aire poco más que el azar.

Las dos mediciones no usan la misma etiqueta, y en vuelo predomina el follaje, que es un caso difícil. Aun así, la brecha es demasiado grande para atribuirla solo a eso. Se identificaron tres diferencias entre lo que se validó y lo que voló:

- Una prueba interna del estimador tenía el signo invertido, lo que dejaba casi siempre baja la confianza del TTC.
- Los umbrales se calibraron con imágenes de 320 píxeles de ancho y se usaron con imágenes de 640.
- Durante los giros el estimador se inhibe, y un dron que esquiva gira mucho: en los brazos que maniobran, la percepción era nueva solo en el 37 al 41 % de los ciclos.

Lo natural sería pensar que alcanza con corregir el signo. Se probó, fuera de vuelo, sobre tres corridas grabadas. La detección de obstáculos subió de 0.20 a 0.37, pero las falsas alarmas subieron con ella, de 0.27 a 0.38. **Más evasiones, sin mejor criterio.** El error era real, pero no era la explicación.

Este hallazgo también cambia la lectura de la sección 6. Si la percepción discriminaba tan poco en vuelo, que los brazos con evasión completen sus misiones se debe probablemente menos a ver bien que a poder destrabarse.

La recomendación es general: un AUC obtenido en recorridos controlados describe esos recorridos. Antes de confiar en él hay que volver a medirlo con los datos que produce el sistema completo cuando decide por sí mismo, porque sus propias maniobras cambian lo que la cámara ve.

## 9. Las fallas que no avisan

Cuando un sistema incluye un modelo de lenguaje, se tiende a sospechar del modelo: que invente, que razone mal o que responda con un formato inválido. En este proyecto, las fallas más difíciles de encontrar estuvieron **en las interfaces: en lo que un componente entrega y en cómo lo interpreta el siguiente**. Ocurrieron durante el desarrollo, en corridas de diagnóstico anteriores a los 210 vuelos, y se documentan como casos, sin medir su frecuencia. Se agrupan en seis familias (Tabla 6).

*Tabla 6. Familias de fallas en las interfaces.*

| Falla | Qué pasaba | Consecuencia |
|---|---|---|
| Vacío leído como libre | La percepción sin datos entregaba una lista vacía y el control entendía «no hay obstáculos» | Avance a ciegas |
| Imágenes desfasadas | Llegaban fotogramas repetidos o de otro momento | Movimiento mal inferido |
| Escala equivocada | Faltaba un factor de normalización de 1/8 | Obstáculos en todas partes |
| Estado descartado | La biblioteca del grafo borraba en silencio las variables no declaradas | Ascenso acumulado de unos 356 m |
| Sensores degradados | Canales de color invertidos; inclinación siempre en cero | Decisiones sobre datos corruptos |
| Respuesta mal ejecutada | La respuesta del VLM se interpretaba en otro marco de referencia, o no se leía | Maniobras contrarias o ajenas a lo que dijo el modelo |

La última familia muestra bien el problema. En un caso, el modelo indicó que el rumbo hacia el destino estaba libre, y el dron giró hacia el lado contrario: las imágenes se rotulaban con el rumbo absoluto y el programa leía ese número como un ángulo relativo. En otro, el código buscaba en la respuesta un campo que no existía y, al no encontrarlo, usaba un valor por defecto. Toda respuesta terminaba en la misma orden, evadir a la derecha, sin importar lo que el modelo hubiera dicho.

**Ninguna de estas fallas produjo un error.** El modelo respondía JSON válido, el programa seguía y el dron volaba. Los indicadores agregados tampoco las mostraban; en ese período registraban entre un 75 y un 80 % de bloqueos «resueltos», en vuelos que nunca llegaron a destino.

### 9.1 La interfaz impedía evaluar al modelo

La consecuencia más seria fue sobre el conocimiento, no sobre el vuelo. Mientras la interfaz distorsionaba las respuestas, cada mal resultado tenía una explicación a mano que no era el modelo. Se corregía un error, se agregaba una regla para compensar otro, y la pregunta de fondo, si el modelo distingue algo, seguía sin respuesta. Llegaron a acumularse seis capas de reglas sobre la decisión del modelo. Cuando se midió su efecto, ninguna acercaba al dron a su destino.

Recién con la interfaz corregida y un banco con etiquetas independientes apareció el resultado de la sección 3. El límite final era la capacidad del modelo; la interfaz había impedido verlo.

### 9.2 Lo que sí permitió encontrarlas

Cuatro prácticas funcionaron:

1. **Distinguir «no hay» de «no sé».** La percepción devuelve un objeto que declara si tiene evidencia, y ningún componente puede leer su ausencia como espacio libre. Es, en software, la advertencia clásica de la estadística: la ausencia de evidencia no es evidencia de ausencia ([Altman y Bland, 1995](#ref-altman-1995)).
2. **Guardar exactamente lo que recibió el modelo.** La inversión de colores se descubrió al mirar las imágenes enviadas, no las capturadas.
3. **Rechazar en lugar de completar.** Si una respuesta no cumple el esquema, no produce ninguna acción. Un valor por defecto convierte un error en una orden.
4. **Probar el sistema armado.** Las variables descartadas solo desaparecían con el grafo compilado; las pruebas de cada parte por separado pasaban.

## 10. Qué se lleva quien diseña un sistema así

**Elegir la herramienta por la pregunta.** Si la decisión depende de una distancia, conviene un modelo que produzca distancias. Un VLM pequeño puede ser útil donde la decisión depende de reconocer algo. Ser más general no lo hizo mejor en la tarea específica, y sí diez veces más lento.

**Medir la fuente antes de ponerla a decidir.** Un banco con etiquetas de referencia cuesta mucho menos que una campaña de vuelos y responde algo que los vuelos no pueden: si el componente sabe contestar lo que se le pregunta. Dos controles resultaron reveladores: comparar la respuesta con la que daría sin mirar la imagen, y hacerle la misma pregunta a otra fuente para confirmar que tiene respuesta.

**Empezar por la salida de emergencia.** Antes de agregar inteligencia para elegir el mejor camino conviene asegurarse de que el sistema pueda destrabarse. En dos de tres escenarios, una evasión simple con un escape elemental completó 9 misiones de 10, donde el control que no tenía ninguna de las dos cosas completó 0.

**Dedicarle al rival el mismo cuidado que al sistema propio.** El límite principal de este trabajo es una línea de base con defectos, detectados cuando los vuelos ya estaban hechos. Una referencia débil no invalida lo medido, pero deja sin respuesta la pregunta más interesante.

**Incluir el brazo que falta.** Para afirmar que un componente aporta hay que correr el sistema sin él.

## 11. Límites

Además de los ya señalados, conviene tener presentes estos:

- **Todo es simulación.** La dinámica simulada se comparó con telemetría de drones comerciales y resultó más ágil y menos amortiguada que la real; esa brecha no se corrigió. No hubo vuelos con hardware.
- **Las imágenes son sintéticas.** La red de profundidad se evaluó sobre el mismo render del que salen sus etiquetas, y con una cámara real puede rendir menos.
- **Las repeticiones no son muestras independientes del mundo.** Las 10 corridas de cada brazo parten de la misma posición, en la misma sesión del simulador. Los intervalos describen la variabilidad de esa sesión, no la de otras rutas o ciudades.
- **Hay un escenario por tipo de dificultad.** Cada efecto es, hasta que se replique, una propiedad de esa geometría.
- **La potencia es limitada.** Con 10 corridas, un efecto grande puede no alcanzar significancia. Ocurrió con `depth2loop` frente a `fsm:blind` en el corredor arbolado (δ = +0.73, p corregido 0.071). «No significativo» se lee aquí como «no detectado», no como «inexistente».
- **Los tiempos en ruta libre solo cuentan las misiones completadas**, de modo que no penalizan las fallas.

## 12. Qué sigue

El paso inmediato es cerrar la pregunta que quedó abierta: corregir la máquina de estados, repetir las comparaciones y agregar el brazo `depth2loop` sin capa deliberativa. También volar los escenarios con obstrucción con y sin plan de ruta, y medir los contactos con un detector que vea el follaje.

Para el VLM hay dos caminos. Uno es repetir el banco con otros modelos, incluidos algunos que hoy no entran a bordo, para saber si el límite es del tamaño, de la cuantización o de la tarea. El otro es un ajuste fino con las más de 7500 consultas registradas en los vuelos con obstrucción, que se pueden etiquetar automáticamente con la profundidad del simulador. Después viene la transferencia a una computadora de a bordo y a un cuadricóptero real.

## 13. Conclusión

Un VLM de 1.6 B de parámetros, a bordo y sin ajuste, no sirvió para decidir hacia dónde volar: respondió con un formato perfecto y sin relación útil con la escena. Una red de profundidad 64 veces más chica contestó la misma pregunta con las mismas imágenes. El VLM mostró señal en otra parte, reconociendo sobre un mapa qué hay debajo de una ruta, aunque todavía sin una mejora neta demostrada.

En vuelo, la deliberación costó tiempo cuando no hacía falta, y no se pudo demostrar que ayudara cuando sí. Lo que separó completar la misión de quedar trabado fue más modesto: evadir y tener una manera de salir.

Los resultados negativos de este trabajo comparten un origen. En cada caso había un indicador que decía otra cosa: respuestas bien formadas, bloqueos «resueltos», cero colisiones, un AUC de 0.96, diferencias significativas. Lo que permitió leerlos bien fue tener una referencia independiente contra la cual compararlos. **En un sistema que combina control clásico y modelos aprendidos, auditar lo que pasa entre los componentes es condición para poder decir algo sobre cualquiera de ellos.**

## Contribuciones de autoría

Jorge Enrique Nicolau diseñó y construyó el sistema, realizó los experimentos y el análisis, y escribió el trabajo. Ezequiel Nuske supervisó la investigación, revisó el trabajo y cuestionó sus planteos.

## Datos y código

- **Datos de los 210 vuelos** (en Google Drive, todavía sin DOI): [bit.ly/dlm-data](https://bit.ly/dlm-data)
- **Seis vuelos seleccionados** (con DOI): [doi.org/10.57967/hf/12470](https://doi.org/10.57967/hf/12470)
- **Entornos de simulación**: [bit.ly/dlm-ueenv](https://bit.ly/dlm-ueenv)
- **Código y cuadernos**: [github.com/georgsmeinung/dronelm](https://github.com/georgsmeinung/dronelm). NB1 reproduce el análisis de los vuelos y NB5, el del banco de prueba.
- **Vuelos para ver en el navegador**: [jorgenicolau.ar/dronelm/vuelos](https://jorgenicolau.ar/dronelm/vuelos/)
- **Detalle en el informe**: [metodología](https://jorgenicolau.ar/dronelm/informe/10-METODOLOGIA-EXPERIMENTAL.html), [resultados](https://jorgenicolau.ar/dronelm/informe/11-RESULTADOS.html), [validación del TTC](https://jorgenicolau.ar/dronelm/informe/07-ESTIMACION-TTC.html), [modos de falla](https://jorgenicolau.ar/dronelm/informe/09-MODOS-DE-FALLA-LLM.html) y [conclusiones](https://jorgenicolau.ar/dronelm/informe/12-CONCLUSIONES.html)

En el código y en los datos, `depth2loop` figura como `slm`, un nombre heredado de las versiones en que el lazo lento consultaba al VLM. Los seis escenarios de la sección 2.3 son, en orden, `minisim_clear`, `citysim_clear`, `townsim_clear`, `townsim_ini`, `townsim_calib_cruce_frontal` y `citysim_pilot`.

## Referencias

<a id="ref-altman-1995" class="ref-anchor"></a>Altman, D. G., & Bland, J. M. (1995). Statistics notes: Absence of evidence is not evidence of absence. *BMJ*, *311*(7003), 485. <https://doi.org/10.1136/bmj.311.7003.485>

<a id="ref-anderson-2018" class="ref-anchor"></a>Anderson, P., Chang, A., Chaplot, D. S., Dosovitskiy, A., Gupta, S., Koltun, V., Kosecka, J., Malik, J., Mottaghi, R., Savva, M., & Zamir, A. R. (2018). *On Evaluation of Embodied Navigation Agents*. arXiv:1807.06757. <https://arxiv.org/abs/1807.06757>

<a id="ref-cliff-1993" class="ref-anchor"></a>Cliff, N. (1993). Dominance statistics: Ordinal analyses to answer ordinal questions. *Psychological Bulletin*, *114*(3), 494-509. <https://doi.org/10.1037/0033-2909.114.3.494>

<a id="ref-fawcett-2006" class="ref-anchor"></a>Fawcett, T. (2006). An introduction to ROC analysis. *Pattern Recognition Letters*, *27*(8), 861-874. <https://doi.org/10.1016/j.patrec.2005.10.010>

<a id="ref-gat-1998" class="ref-anchor"></a>Gat, E. (1998). On three-layer architectures. En D. Kortenkamp, R. P. Bonasso, & R. Murphy (Eds.), *Artificial Intelligence and Mobile Robots: Case Studies of Successful Robot Systems* (pp. 195-210). AAAI Press / MIT Press. <https://u.cs.biu.ac.il/~kaminkg/teach/current/intsys/readings/on-three-layer-arch-tla-1998.pdf>

<a id="ref-jansen-2023" class="ref-anchor"></a>Jansen, W., Verreycken, E., Schenck, A., Blanquart, J.-E., Verhulst, C., Huebel, N., & Steckel, J. (2023). *Cosys-AirSim: A Real-Time Simulation Framework Expanded for Complex Industrial Applications*. <https://arxiv.org/abs/2303.13381>

<a id="ref-lee-1976" class="ref-anchor"></a>Lee, D. N. (1976). A theory of visual control of braking based on information about time-to-collision. *Perception*, *5*(4), 437-459. <https://doi.org/10.1068/p050437>

<a id="ref-longuet-higgins-1980" class="ref-anchor"></a>Longuet-Higgins, H. C., & Prazdny, K. (1980). The interpretation of a moving retinal image. *Proceedings of the Royal Society of London. Series B. Biological Sciences*, *208*(1173), 385-397. <https://doi.org/10.1098/rspb.1980.0057>

<a id="ref-saxena-2025" class="ref-anchor"></a>Saxena, P., Raghuvanshi, N., & Goveas, N. (2025). *UAV-VLN: End-to-End Vision Language guided Navigation for UAVs*. <https://arxiv.org/abs/2504.21432>

<a id="ref-sun-2026" class="ref-anchor"></a>Sun, X., Si, W., Ni, W., Li, Y., Wu, D., Xie, F., Guan, R., Xu, H.-Y., Ding, H., & Wu, Y. (2026). *AutoFly: Vision-Language-Action model for UAV autonomous navigation in the wild*. arXiv:2602.09657. <https://arxiv.org/abs/2602.09657>

<a id="ref-tian-2025" class="ref-anchor"></a>Tian, Y., Lin, F., Li, Y., Zhang, T., Zhang, Q., Fu, X., Huang, J., Dai, X., Wang, Y., Tian, C., Li, B., Lv, Y., Kovács, L., & Wang, F.-Y. (2025). UAVs meet LLMs: Overviews and perspectives toward agentic low-altitude mobility. *Information Fusion*. arXiv:2501.02341. <https://arxiv.org/abs/2501.02341>

<a id="ref-vemprala-2023" class="ref-anchor"></a>Vemprala, S., Bonatti, R., Bucker, A., & Kapoor, A. (2023). *ChatGPT for robotics: Design principles and model abilities*. arXiv:2306.17582. <https://arxiv.org/abs/2306.17582>

<a id="ref-yang-2024" class="ref-anchor"></a>Yang, L., Kang, B., Huang, Z., Zhao, Z., Xu, X., Feng, J., & Zhao, H. (2024). Depth Anything V2. *Advances in Neural Information Processing Systems (NeurIPS)*, *37*. arXiv:2406.09414. <https://arxiv.org/abs/2406.09414>. Código y modelos: <https://github.com/DepthAnything/Depth-Anything-V2>
