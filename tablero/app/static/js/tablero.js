/* Tablero Olist · Marketplace — lógica de la página.
   Consume GET /api/filtros y GET /api/datos. Todo el texto que llega de la API
   se escribe con textContent; nunca se inyecta HTML. */

(function () {
  'use strict';

  var MESES_LARGOS = [
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
  ];

  var ETIQUETAS_PAGO = {
    credit_card: 'Tarjeta de crédito',
    boleto: 'Boleto bancario',
    voucher: 'Bono',
    debit_card: 'Tarjeta débito',
    not_defined: 'No definido'
  };

  var COLORES_PAGO = ['#22304C', '#B4552F', '#2E7D5B', '#5C6B85', '#9AA7BB'];

  var formato0 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 });
  var formato1 = new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1
  });
  var formato2 = new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });

  var estado = { anio: 'Todos', estado: 'Todos' };
  var controlador = null;
  var turnoActual = 0;

  var IDS_GRAFICOS = {
    ventas: 'grafico-ventas',
    categorias: 'grafico-categorias',
    estados: 'grafico-estados',
    pagos: 'grafico-pagos',
    entrega: 'grafico-entrega',
    satisfaccion: 'grafico-satisfaccion'
  };

  var VACIOS = {
    ventas: 'vacio-ventas',
    categorias: 'vacio-categorias',
    estados: 'vacio-estados',
    pagos: 'vacio-pagos',
    entrega: 'vacio-entrega',
    satisfaccion: 'vacio-satisfaccion'
  };

  /* ------------------------------------------------------------ utilidades */

  function ref(id) {
    return document.getElementById(id);
  }

  function texto(id, valor) {
    var nodo = ref(id);
    if (nodo) nodo.textContent = valor;
  }

  function textoLectura(id, frase) {
    texto(id, String(frase || '').replace(/\.\./g, '.'));
  }

  function esNumero(valor) {
    return typeof valor === 'number' && isFinite(valor);
  }

  function numero(valor) {
    if (!esNumero(valor)) return '—';
    return formato0.format(valor);
  }

  function dosDecimales(valor) {
    if (!esNumero(valor)) return '—';
    return formato2.format(valor);
  }

  function moneda(valor) {
    if (!esNumero(valor)) return '—';
    return 'R$ ' + formato2.format(valor);
  }

  function monedaCorta(valor) {
    if (!esNumero(valor)) return '—';
    var absoluto = Math.abs(valor);
    if (absoluto >= 1000000000) return 'R$ ' + formato1.format(valor / 1000000000) + ' mil mill.';
    if (absoluto >= 1000000) return 'R$ ' + formato1.format(valor / 1000000) + ' mill.';
    if (absoluto >= 1000) return 'R$ ' + formato1.format(valor / 1000) + ' mil';
    return 'R$ ' + formato2.format(valor);
  }

  function pct(valor) {
    if (!esNumero(valor)) return '—';
    var redondeado = Math.round(valor * 10) / 10;
    if (Math.abs(redondeado - Math.round(redondeado)) < 0.05) {
      return formato0.format(Math.round(redondeado)) + ' %';
    }
    return formato1.format(redondeado) + ' %';
  }

  function pedidosTexto(cantidad) {
    if (!esNumero(cantidad)) return '— pedidos';
    return cantidad === 1 ? '1 pedido' : numero(cantidad) + ' pedidos';
  }

  function capitalizar(textoPlano) {
    if (!textoPlano) return '';
    return textoPlano.charAt(0).toLocaleUpperCase('es') + textoPlano.slice(1);
  }

  function mesLargo(fila) {
    var nombre = MESES_LARGOS[fila.mes - 1] || String(fila.mes);
    return nombre + ' de ' + fila.anio;
  }

  function etiquetaCategoria(categoria) {
    if (categoria === 'sin_categoria') return 'Sin categoría';
    var texto = String(categoria || '').replace(/_/g, ' ').replace(/\s+/g, ' ').trim();
    if (!texto) return '';
    return texto.charAt(0).toLocaleUpperCase('es') + texto.slice(1);
  }

  function etiquetaPago(tipo) {
    return ETIQUETAS_PAGO[tipo] || String(tipo || '');
  }

  function ciudadBonita(ciudad) {
    var conectores = { de: true, da: true, do: true, das: true, dos: true, e: true, del: true, la: true, las: true, los: true, y: true };
    return String(ciudad || '')
      .split(/\s+/)
      .map(function (parte, indice) {
        if (!parte) return parte;
        var minusculas = parte.toLocaleLowerCase('es');
        if (indice > 0 && conectores[minusculas]) return minusculas;
        return minusculas.charAt(0).toLocaleUpperCase('es') + minusculas.slice(1);
      })
      .join(' ');
  }

  function codigoVendedor(id) {
    return String(id || '').slice(0, 8);
  }

  function horaLocal() {
    try {
      return new Intl.DateTimeFormat('es-CO', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      }).format(new Date());
    } catch (error) {
      return '';
    }
  }

  function fechaConsulta(iso) {
    if (!iso) return '—';
    var fecha = new Date(iso);
    if (isNaN(fecha.getTime())) return '—';
    try {
      var dia = new Intl.DateTimeFormat('es-CO', { dateStyle: 'long', timeZone: 'UTC' }).format(fecha);
      var hora = new Intl.DateTimeFormat('es-CO', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
        timeZone: 'UTC'
      }).format(fecha);
      return 'Consulta generada el ' + dia + ' a las ' + hora + ' UTC';
    } catch (error) {
      return 'Consulta generada el ' + iso;
    }
  }

  /* --------------------------------------------------------- carga y estado */

  function ponerCarga(modo) {
    var nodo = ref('estado-carga');
    if (!nodo) return;
    nodo.classList.remove('estado-carga--exito', 'estado-carga--error');
    if (modo === 'exito') {
      nodo.classList.add('estado-carga--exito');
      nodo.textContent = 'Datos actualizados a las ' + horaLocal() + '.';
    } else if (modo === 'error') {
      nodo.classList.add('estado-carga--error');
      nodo.textContent = 'No se pudieron cargar los datos.';
    } else {
      nodo.textContent = 'Cargando datos...';
    }
  }

  function mostrarError(mensaje) {
    var nodo = ref('aviso-error');
    if (!nodo) return;
    nodo.textContent = mensaje;
    nodo.hidden = false;
  }

  function ocultarError() {
    var nodo = ref('aviso-error');
    if (!nodo) return;
    nodo.textContent = '';
    nodo.hidden = true;
  }

  function cargar() {
    var turno = ++turnoActual;
    if (controlador) controlador.abort();
    controlador = new AbortController();
    ponerCarga('cargando');
    ocultarError();

    var url = '/api/datos?anio=' + encodeURIComponent(estado.anio) +
      '&estado=' + encodeURIComponent(estado.estado);

    fetch(url, {
      signal: controlador.signal,
      headers: { Accept: 'application/json' },
      cache: 'no-store'
    })
      .then(function (respuesta) {
        return respuesta.json().then(function (cuerpo) {
          return { ok: respuesta.ok, cuerpo: cuerpo };
        }).catch(function () {
          return { ok: respuesta.ok, cuerpo: null };
        });
      })
      .then(function (resultado) {
        if (turno !== turnoActual) return;
        if (!resultado.ok) {
          var mensaje = resultado.cuerpo && resultado.cuerpo.error && resultado.cuerpo.error.mensaje
            ? resultado.cuerpo.error.mensaje
            : 'No se pudieron cargar los datos del tablero.';
          throw new Error(mensaje);
        }
        if (!resultado.cuerpo) {
          throw new Error('La respuesta del servidor no tiene el formato esperado.');
        }
        pintar(resultado.cuerpo);
        ponerCarga('exito');
      })
      .catch(function (error) {
        if (error && error.name === 'AbortError') return;
        if (turno !== turnoActual) return;
        mostrarError(error && error.message ? error.message : 'No se pudieron cargar los datos del tablero.');
        ponerCarga('error');
      });
  }

  /* ------------------------------------------------------------ filtros */

  function rellenarSelect(select, opciones, preferido) {
    if (!select || !Array.isArray(opciones) || !opciones.length) return preferido;
    var existe = opciones.some(function (opcion) { return opcion.valor === preferido; });
    var seleccionado = existe ? preferido : opciones[0].valor;

    select.replaceChildren();
    opciones.forEach(function (opcion) {
      var elemento = document.createElement('option');
      elemento.value = opcion.valor;
      elemento.textContent = opcion.etiqueta;
      select.appendChild(elemento);
    });
    select.value = seleccionado;
    return seleccionado;
  }

  function refrescarFiltros() {
    fetch('/api/filtros', { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (respuesta) {
        if (!respuesta.ok) return null;
        return respuesta.json().catch(function () { return null; });
      })
      .then(function (cuerpo) {
        if (!cuerpo) return;
        var selectAnio = ref('filtro-anio');
        var selectEstado = ref('filtro-estado');
        if (selectAnio) {
          estado.anio = rellenarSelect(selectAnio, cuerpo.anios, estado.anio);
        }
        if (selectEstado) {
          estado.estado = rellenarSelect(selectEstado, cuerpo.estados, estado.estado);
        }
      })
      .catch(function () {
        /* las opciones del primer render siguen siendo válidas */
      });
  }

  /* --------------------------------------------------------- indicadores */

  function pintarIndicadores(indicadores) {
    var datos = indicadores || {};
    texto('kpi-ventas', moneda(datos.ventas));
    texto('kpi-pedidos', numero(datos.pedidos));
    texto('kpi-ticket', datos.ticket_promedio === null ? '—' : moneda(datos.ticket_promedio));
    texto('kpi-clientes', numero(datos.clientes));
    texto('kpi-calificacion', datos.calificacion_promedio === null ? '—' : dosDecimales(datos.calificacion_promedio));
    texto('kpi-tardias', datos.porcentaje_entrega_tardia === null ? '—' : dosDecimales(datos.porcentaje_entrega_tardia) + ' %');
    texto('kpi-flete', esNumero(datos.flete) && datos.flete > 0 ? 'Flete aparte: ' + moneda(datos.flete) : '');
  }

  function pintarLeyendaPagos(lista) {
    var contenedor = ref('leyenda-pagos');
    if (!contenedor) return;
    contenedor.replaceChildren();

    if (!Array.isArray(lista) || !lista.length) {
      contenedor.hidden = true;
      return;
    }
    contenedor.hidden = false;

    lista.forEach(function (fila, indice) {
      var elemento = document.createElement('li');

      var punto = document.createElement('span');
      punto.className = 'leyenda-punto';
      punto.style.backgroundColor = COLORES_PAGO[indice % COLORES_PAGO.length];
      elemento.appendChild(punto);

      var nombre = document.createElement('span');
      nombre.className = 'leyenda-texto';
      nombre.textContent = etiquetaPago(fila.tipo_pago);
      elemento.appendChild(nombre);

      var valor = document.createElement('span');
      valor.className = 'leyenda-valor';
      valor.textContent = pct(fila.porcentaje);
      elemento.appendChild(valor);

      elemento.title = pedidosTexto(fila.pedidos);
      contenedor.appendChild(elemento);
    });
  }

  /* ----------------------------------------------------------- lecturas */
  function lecturaVentas(datos) {
    var serie = Array.isArray(datos.ventas_por_mes) ? datos.ventas_por_mes : [];
    if (!serie.length) return 'Sin ventas registradas para el filtro seleccionado.';

    if (serie.length === 1) {
      var unico = serie[0];
      return 'Con el filtro actual solo hay un mes con ventas: ' + mesLargo(unico) +
        ', con ' + monedaCorta(unico.ventas) + ' en ' + pedidosTexto(unico.pedidos) + '.';
    }

    var mejor = serie.reduce(function (maximo, fila) {
      return fila.ventas > maximo.ventas ? fila : maximo;
    }, serie[0]);
    var total = serie.reduce(function (suma, fila) { return suma + fila.ventas; }, 0);
    var participacion = total > 0 ? pct((mejor.ventas / total) * 100) : null;
    var promedio = total / serie.length;

    return capitalizar(mesLargo(mejor)) + ' fue el mejor mes, con ' + monedaCorta(mejor.ventas) +
      (participacion ? ' (' + participacion + ' de las ventas del periodo)' : '') +
      '; el promedio mensual fue de ' + monedaCorta(promedio) + '.';
  }

  function lecturaCategorias(datos) {
    var lista = Array.isArray(datos.categorias) ? datos.categorias : [];
    if (!lista.length) return 'Sin ventas por categoría para el filtro seleccionado.';

    var totales = datos.meta && datos.meta.totales ? datos.meta.totales : {};
    var distintas = esNumero(totales.categorias_distintas) ? totales.categorias_distintas : lista.length;
    var primera = lista[0];

    if (lista.length === 1) {
      return 'Una sola categoría reúne las ventas del filtro: ' + etiquetaCategoria(primera.categoria) +
        ', con ' + monedaCorta(primera.ventas) + ' (' + pct(primera.porcentaje) + ' del total).';
    }

    var cobertura = lista[lista.length - 1].porcentaje_acumulado;
    var encabezado = lista.length >= 10
      ? 'Las 10 categorías principales concentran'
      : 'Las ' + lista.length + ' categorías con más ventas concentran';

    var frase = encabezado + ' el ' + pct(cobertura) + ' de las ventas; ' +
      etiquetaCategoria(primera.categoria) + ' lidera con ' + monedaCorta(primera.ventas) + '.';

    if (distintas > lista.length) {
      frase += ' En el periodo hay ' + numero(distintas) + ' categorías con ventas.';
    }
    return frase;
  }

  function lecturaEstados(datos) {
    var lista = Array.isArray(datos.estados) ? datos.estados : [];
    if (!lista.length) return 'Sin ventas por estado para el filtro seleccionado.';

    var primera = lista[0];
    if (lista.length === 1) {
      return 'Todas las ventas del filtro se concentran en ' + primera.estado +
        ' (' + monedaCorta(primera.ventas) + '), con ' + numero(primera.clientes) + ' clientes.';
    }

    var suma = lista.reduce(function (total, fila) { return total + fila.porcentaje; }, 0);
    var frase = primera.estado + ' concentra el ' + pct(primera.porcentaje) + ' de las ventas (' +
      monedaCorta(primera.ventas) + '); entre los ' + lista.length + ' estados mostrados se reúne el ' +
      pct(Math.min(suma, 100)) + ' del total.';

    if (lista.length > 2) {
      frase += ' Le siguen ' + lista[1].estado + ' (' + pct(lista[1].porcentaje) + ') y ' +
        lista[2].estado + ' (' + pct(lista[2].porcentaje) + ').';
    }
    return frase;
  }

  function lecturaPagos(datos) {
    var lista = Array.isArray(datos.pagos) ? datos.pagos : [];
    if (!lista.length) return 'Sin pagos registrados para el filtro seleccionado.';

    var total = lista.reduce(function (suma, fila) { return suma + fila.pedidos; }, 0);
    var primera = lista[0];
    var base = total === 1
      ? 'del único pedido con pago registrado'
      : 'de los ' + numero(total) + ' pedidos con pago registrado';

    var frase = etiquetaPago(primera.tipo_pago) + ' concentra el ' + pct(primera.porcentaje) + ' ' + base;
    var siguientes = lista.slice(1, 3).map(function (fila) {
      return etiquetaPago(fila.tipo_pago) + ' (' + pct(fila.porcentaje) + ')';
    });

    if (siguientes.length === 1) {
      frase += '; le sigue ' + siguientes[0] + '.';
    } else if (siguientes.length >= 2) {
      frase += '; le siguen ' + siguientes[0] + ' y ' + siguientes[1] + '.';
    } else {
      frase += '.';
    }
    return frase;
  }

  function lecturaEntrega(datos) {
    var serie = Array.isArray(datos.entrega_por_mes) ? datos.entrega_por_mes : [];
    var medidos = serie.filter(function (fila) {
      return esNumero(fila.dias_promedio) && fila.pedidos_medidos > 0;
    });

    if (!medidos.length) {
      if (datos.indicadores && datos.indicadores.pedidos === 0) {
        return 'Sin pedidos para el filtro seleccionado, así que no hay entregas que medir.';
      }
      return 'Ningún pedido del filtro tiene fecha de entrega registrada.';
    }

    if (medidos.length === 1) {
      var unico = medidos[0];
      return 'El único mes con entregas medidas es ' + mesLargo(unico) + ': ' +
        dosDecimales(unico.dias_promedio) + ' días en promedio y ' +
        pct(unico.porcentaje_tardio) + ' de pedidos tardíos sobre ' +
        numero(unico.pedidos_medidos) + ' pedidos medidos.';
    }

    var peso = medidos.reduce(function (suma, fila) { return suma + fila.pedidos_medidos; }, 0);
    var dias = medidos.reduce(function (suma, fila) {
      return suma + fila.dias_promedio * fila.pedidos_medidos;
    }, 0) / peso;
    var tardio = medidos.reduce(function (suma, fila) {
      return suma + (esNumero(fila.porcentaje_tardio) ? fila.porcentaje_tardio : 0) * fila.pedidos_medidos;
    }, 0) / peso;
    var peor = medidos.reduce(function (maximo, fila) {
      return (fila.porcentaje_tardio || 0) > (maximo.porcentaje_tardio || 0) ? fila : maximo;
    }, medidos[0]);

    return 'Los pedidos medidos tardaron ' + dosDecimales(dias) + ' días en promedio y el ' +
      pct(tardio) + ' llegó tarde; el peor mes fue ' + mesLargo(peor) + ', con ' +
      pct(peor.porcentaje_tardio) + '.';
  }

  function lecturaSatisfaccion(datos) {
    var bloque = datos.satisfaccion || {};
    var total = esNumero(bloque.pedidos_con_calificacion) ? bloque.pedidos_con_calificacion : 0;

    if (!total) {
      if (datos.indicadores && datos.indicadores.pedidos === 0) {
        return 'Sin pedidos para el filtro seleccionado, así que no hay calificaciones que promediar.';
      }
      return 'Ningún pedido del filtro tiene calificación registrada.';
    }

    var frase = total === 1
      ? 'El único pedido calificado tiene ' + dosDecimales(bloque.promedio) + ' estrellas.'
      : 'Los ' + numero(total) + ' pedidos calificados promedian ' +
        dosDecimales(bloque.promedio) + ' estrellas.';

    var aTiempo = bloque.promedio_a_tiempo;
    var tardio = bloque.promedio_tardio;

    if (esNumero(aTiempo) && esNumero(tardio)) {
      var diferencia = Math.abs(aTiempo - tardio);
      frase += ' Con entrega a tiempo promedian ' + dosDecimales(aTiempo) +
        ' y con entrega tardía ' + dosDecimales(tardio) +
        (diferencia >= 0.005 ? ': ' + dosDecimales(diferencia) + ' estrellas de diferencia.' : ', sin diferencia.');
    } else if (esNumero(aTiempo)) {
      frase += ' Con entrega a tiempo promedian ' + dosDecimales(aTiempo) +
        '; no hay pedidos tardíos con calificación en este filtro.';
    } else if (esNumero(tardio)) {
      frase += ' Con entrega tardía promedian ' + dosDecimales(tardio) +
        '; no hay pedidos puntuales con calificación en este filtro.';
    }

    return frase;
  }

  function lecturaVendedores(datos) {
    var lista = Array.isArray(datos.vendedores) ? datos.vendedores : [];
    if (!lista.length) return 'Sin vendedores con ventas para el filtro seleccionado.';

    var primero = lista[0];
    var suma = lista.reduce(function (total, fila) { return total + fila.ventas; }, 0);
    var frase = codigoVendedor(primero.id_vendedor) + ' (' + ciudadBonita(primero.ciudad) + ', ' +
      primero.estado + ') lidera con ' + monedaCorta(primero.ventas) + ' en ' +
      pedidosTexto(primero.pedidos) + '.';

    if (lista.length === 1) {
      frase += ' Es el único vendedor con ventas en el filtro.';
      return frase;
    }

    var ventasTotales = datos.indicadores && esNumero(datos.indicadores.ventas)
      ? datos.indicadores.ventas
      : null;
    var participacion = ventasTotales ? pct((suma / ventasTotales) * 100) : null;

    frase += ' Los ' + lista.length + ' primeros vendedores suman ' + monedaCorta(suma) +
      (participacion ? ' (' + participacion + ' de las ventas).' : '.');
    return frase;
  }

  /* ------------------------------------------------------------ gráficos */

  function mostrarVacio(clave, vacio, mensaje) {
    var nodo = ref(VACIOS[clave]);
    if (!nodo) return;
    if (vacio) {
      nodo.textContent = mensaje || 'Sin datos para este filtro.';
      nodo.hidden = false;
    } else {
      nodo.hidden = true;
    }
  }

  function pintarGraficos(datos) {
    var graficos = window.TableroGraficos;

    if (!graficos || !graficos.disponible()) {
      Object.keys(VACIOS).forEach(function (clave) {
        mostrarVacio(clave, true, 'No se pudo cargar la librería de gráficos. Revise la conexión y recargue la página.');
      });
      return;
    }

    var ventas = Array.isArray(datos.ventas_por_mes) ? datos.ventas_por_mes : [];
    graficos.ventasPorMes(ventas);
    mostrarVacio('ventas', ventas.length === 0);

    var categorias = Array.isArray(datos.categorias) ? datos.categorias : [];
    graficos.categoriasPareto(categorias);
    mostrarVacio('categorias', categorias.length === 0);

    var estados = Array.isArray(datos.estados) ? datos.estados : [];
    graficos.estadosVentas(estados);
    mostrarVacio('estados', estados.length === 0);

    var pagos = Array.isArray(datos.pagos) ? datos.pagos : [];
    graficos.pagosAnillo(pagos, ETIQUETAS_PAGO);
    mostrarVacio('pagos', pagos.length === 0);

    var entrega = Array.isArray(datos.entrega_por_mes) ? datos.entrega_por_mes : [];
    graficos.entregaPorMes(entrega);
    mostrarVacio('entrega', entrega.length === 0);

    graficos.satisfaccion(datos.satisfaccion || {});
    mostrarVacio('satisfaccion', !datos.satisfaccion || !datos.satisfaccion.pedidos_con_calificacion);
  }

  /* --------------------------------------------------------------- tabla */

  function pintarVendedores(lista) {
    var cuerpo = ref('tabla-vendedores');
    if (!cuerpo) return;
    cuerpo.replaceChildren();

    if (!Array.isArray(lista) || !lista.length) {
      var filaVacia = document.createElement('tr');
      var celdaVacia = document.createElement('td');
      celdaVacia.colSpan = 6;
      celdaVacia.className = 'tabla-vacia';
      celdaVacia.textContent = 'Sin datos para este filtro.';
      filaVacia.appendChild(celdaVacia);
      cuerpo.appendChild(filaVacia);
      return;
    }

    lista.forEach(function (vendedor, indice) {
      var fila = document.createElement('tr');

      var posicion = document.createElement('td');
      posicion.className = 'posicion';
      posicion.textContent = String(indice + 1);
      fila.appendChild(posicion);

      var codigo = document.createElement('td');
      var codigoTexto = document.createElement('span');
      codigoTexto.className = 'codigo';
      codigoTexto.textContent = codigoVendedor(vendedor.id_vendedor);
      codigoTexto.title = String(vendedor.id_vendedor || '');
      codigo.appendChild(codigoTexto);
      fila.appendChild(codigo);

      var ciudad = document.createElement('td');
      ciudad.textContent = ciudadBonita(vendedor.ciudad);
      fila.appendChild(ciudad);

      var uf = document.createElement('td');
      uf.textContent = String(vendedor.estado || '');
      uf.setAttribute('data-etiqueta', '·');
      fila.appendChild(uf);

      var ventas = document.createElement('td');
      ventas.className = 'num';
      ventas.textContent = moneda(vendedor.ventas);
      ventas.setAttribute('data-etiqueta', 'Ventas');
      fila.appendChild(ventas);

      var pedidos = document.createElement('td');
      pedidos.className = 'num';
      pedidos.textContent = numero(vendedor.pedidos);
      pedidos.setAttribute('data-etiqueta', 'Pedidos');
      fila.appendChild(pedidos);

      cuerpo.appendChild(fila);
    });
  }

  /* ------------------------------------------------------- advertencias y pie */

  function pintarAdvertencias(datos) {
    var lista = ref('aviso-advertencias');
    if (!lista) return;
    lista.replaceChildren();

    var mensajes = datos.meta && Array.isArray(datos.meta.advertencias)
      ? datos.meta.advertencias
      : [];

    mensajes.forEach(function (mensaje) {
      var elemento = document.createElement('li');
      elemento.textContent = String(mensaje);
      lista.appendChild(elemento);
    });

    lista.hidden = mensajes.length === 0;
  }

  function pintarPie(datos) {
    var generado = datos.meta ? datos.meta.generado_en : null;
    texto('pie-fecha', 'Fecha de la consulta: ' + fechaConsulta(generado));
  }

  /* -------------------------------------------------------------- pintar */

  function pintar(datos) {
    pintarIndicadores(datos.indicadores);
    pintarAdvertencias(datos);
    pintarPie(datos);

    textoLectura('lectura-ventas', lecturaVentas(datos));
    textoLectura('lectura-categorias', lecturaCategorias(datos));
    textoLectura('lectura-estados', lecturaEstados(datos));
    textoLectura('lectura-pagos', lecturaPagos(datos));
    textoLectura('lectura-entrega', lecturaEntrega(datos));
    textoLectura('lectura-satisfaccion', lecturaSatisfaccion(datos));
    textoLectura('lectura-vendedores', lecturaVendedores(datos));

    var satisfaccion = datos.satisfaccion || {};
    texto('p6-tiempo', esNumero(satisfaccion.promedio_a_tiempo) ? dosDecimales(satisfaccion.promedio_a_tiempo) : '—');
    texto('p6-tardio', esNumero(satisfaccion.promedio_tardio) ? dosDecimales(satisfaccion.promedio_tardio) : '—');

    pintarVendedores(datos.vendedores);
    pintarLeyendaPagos(datos.pagos);
    pintarGraficos(datos);
  }

  /* ---------------------------------------------------------------- inicio */

  function iniciar() {
    var selectAnio = ref('filtro-anio');
    var selectEstado = ref('filtro-estado');

    if (selectAnio) {
      estado.anio = selectAnio.value || 'Todos';
      selectAnio.addEventListener('change', function () {
        estado.anio = selectAnio.value || 'Todos';
        cargar();
      });
    }

    if (selectEstado) {
      estado.estado = selectEstado.value || 'Todos';
      selectEstado.addEventListener('change', function () {
        estado.estado = selectEstado.value || 'Todos';
        cargar();
      });
    }

    var boton = ref('boton-limpiar');
    if (boton) {
      boton.addEventListener('click', function () {
        if (selectAnio) selectAnio.value = 'Todos';
        if (selectEstado) selectEstado.value = 'Todos';
        estado.anio = 'Todos';
        estado.estado = 'Todos';
        cargar();
      });
    }

    ponerCarga('cargando');
    refrescarFiltros();
    cargar();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
