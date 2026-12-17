/* Gráficos del tablero Olist (Chart.js).
   Cada gráfico se destruye antes de recrearse para no acumular instancias.
   Este archivo no consulta el servidor: recibe los datos ya cargados. */

(function () {
  'use strict';

  var AZUL = '#22304C';
  var TERRACOTA = '#B4552F';
  var VERDE = '#2E7D5B';
  var GRIS = '#5C6B85';
  var GRIS_CLARO = '#9AA7BB';
  var REJILLA = '#E8ECF2';
  var FUENTE = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif";

  var formatoNumero = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 });
  var formatoUnDecimal = new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1
  });
  var formatoDosDecimales = new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });

  var registro = {};

  function disponible() {
    return typeof window.Chart !== 'undefined' && window.Chart !== null;
  }

  function dinero(valor) {
    if (typeof valor !== 'number' || !isFinite(valor)) return '—';
    return 'R$ ' + formatoDosDecimales.format(valor);
  }

  function dineroCorto(valor) {
    if (typeof valor !== 'number' || !isFinite(valor)) return '—';
    var absoluto = Math.abs(valor);
    if (absoluto >= 1000000000) return 'R$ ' + formatoUnDecimal.format(valor / 1000000000) + ' mil mill.';
    if (absoluto >= 1000000) return 'R$ ' + formatoUnDecimal.format(valor / 1000000) + ' mill.';
    if (absoluto >= 1000) return 'R$ ' + formatoUnDecimal.format(valor / 1000) + ' mil';
    return 'R$ ' + formatoNumero.format(valor);
  }

  function porcentaje(valor) {
    if (typeof valor !== 'number' || !isFinite(valor)) return '—';
    return formatoUnDecimal.format(valor) + ' %';
  }

  function numero(valor) {
    if (typeof valor !== 'number' || !isFinite(valor)) return '—';
    return formatoNumero.format(valor);
  }

  function destruir(clave) {
    if (registro[clave]) {
      try {
        registro[clave].destroy();
      } catch (error) {
        /* la instancia ya no es utilizable */
      }
      delete registro[clave];
    }
  }

  function destruirTodos() {
    Object.keys(registro).forEach(destruir);
  }

  function crear(clave, configuracion) {
    if (!disponible()) return null;
    var lienzo = document.getElementById(clave);
    if (!lienzo) return null;
    destruir(clave);
    var grafico = new window.Chart(lienzo.getContext('2d'), configuracion);
    registro[clave] = grafico;
    return grafico;
  }

  function ejesBase() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: { color: GRIS, font: { size: 11, family: FUENTE } }
        },
        y: {
          beginAtZero: true,
          grid: { color: REJILLA, drawTicks: false },
          border: { display: false },
          ticks: { color: GRIS, font: { size: 11, family: FUENTE } }
        }
      }
    };
  }

  var tooltipBase = {
    backgroundColor: AZUL,
    titleColor: '#FFFFFF',
    bodyColor: '#FFFFFF',
    titleFont: { size: 12, family: FUENTE, weight: '600' },
    bodyFont: { size: 12, family: FUENTE },
    padding: 9,
    cornerRadius: 4,
    displayColors: false
  };

  function etiquetaMes(fila, mesesCortos) {
    var mes = mesesCortos[fila.mes - 1] || String(fila.mes);
    return mes + ' ' + fila.anio;
  }

  var MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

  /* P1 — ventas por mes */
  function ventasPorMes(serie) {
    var filas = Array.isArray(serie) ? serie : [];
    var etiquetas = filas.map(function (fila) { return etiquetaMes(fila, MESES_CORTOS); });
    var valores = filas.map(function (fila) {
      return typeof fila.ventas === 'number' ? fila.ventas : null;
    });

    return crear('grafico-ventas', {
      type: 'line',
      data: {
        labels: etiquetas,
        datasets: [{
          label: 'Ventas',
          data: valores,
          borderColor: AZUL,
          backgroundColor: 'rgba(34, 48, 76, 0.07)',
          fill: true,
          tension: 0.25,
          borderWidth: 2,
          pointRadius: 2,
          pointBackgroundColor: AZUL,
          pointBorderColor: AZUL
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: Object.assign({}, tooltipBase, {
            callbacks: {
              label: function (contexto) {
                return 'Ventas: ' + dinero(contexto.parsed.y);
              },
              afterBody: function (elementos) {
                var fila = filas[elementos[0].dataIndex];
                if (!fila) return '';
                return [
                  'Pedidos: ' + numero(fila.pedidos),
                  'Ticket promedio: ' + dinero(fila.ticket_promedio)
                ];
              }
            }
          })
        },
        scales: {
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: GRIS,
              maxRotation: 0,
              autoSkip: true,
              maxTicksLimit: 8,
              font: { size: 10.5, family: FUENTE }
            }
          },
          y: {
            beginAtZero: true,
            grid: { color: REJILLA, drawTicks: false },
            border: { display: false },
            ticks: {
              color: GRIS,
              font: { size: 10.5, family: FUENTE },
              callback: function (valor) { return dineroCorto(valor); }
            }
          }
        }
      }
    });
  }

  /* Etiqueta visible de una categoría: sin guiones bajos y con mayúscula inicial. */
  function etiquetaCategoria(categoria) {
    if (categoria === 'sin_categoria') return 'Sin categoría';
    var texto = String(categoria || '').replace(/_/g, ' ').replace(/\s+/g, ' ').trim();
    if (!texto) return '';
    return texto.charAt(0).toLocaleUpperCase('es') + texto.slice(1);
  }

  /* Parte los nombres largos en dos renglones equilibrados para que se vean completos. */
  function partirEtiqueta(texto, maximo) {
    if (!texto || texto.length <= maximo) return texto;
    var palabras = texto.split(' ');
    if (palabras.length < 2) return texto;
    var mejor = null;
    for (var i = 1; i < palabras.length; i++) {
      var primera = palabras.slice(0, i).join(' ');
      var segunda = palabras.slice(i).join(' ');
      var mayor = Math.max(primera.length, segunda.length);
      if (!mejor || mayor < mejor.mayor) {
        mejor = { mayor: mayor, lineas: [primera, segunda] };
      }
    }
    return mejor ? mejor.lineas : texto;
  }

  /* P2 - Pareto de categorías (barras horizontales + acumulado) */
  function categoriasPareto(categorias) {
    var filas = Array.isArray(categorias) ? categorias : [];
    var etiquetas = filas.map(function (fila) {
      return etiquetaCategoria(fila.categoria);
    });
    var ventas = filas.map(function (fila) { return fila.ventas; });
    var acumulados = filas.map(function (fila) { return fila.porcentaje_acumulado; });

    var opciones = ejesBase();
    opciones.indexAxis = 'y';
    opciones.layout = { padding: { top: 4 } };
    opciones.scales = {
      x: {
        beginAtZero: true,
        grid: { color: REJILLA, drawTicks: false },
        border: { display: false },
        ticks: {
          color: GRIS,
          font: { size: 10, family: FUENTE },
          maxTicksLimit: 5,
          callback: function (valor) { return dineroCorto(valor); }
        }
      },
      x2: {
        position: 'top',
        beginAtZero: true,
        suggestedMax: 100,
        grid: { display: false },
        border: { display: false },
        ticks: {
          color: TERRACOTA,
          font: { size: 10, family: FUENTE },
          stepSize: 25,
          callback: function (valor) { return valor + ' %'; }
        }
      },
      y: {
        grid: { display: false },
        border: { display: false },
        ticks: {
          color: AZUL,
          font: { size: 10.5, family: FUENTE },
          autoSkip: false,
          callback: function (valor, indice) {
            return partirEtiqueta(etiquetas[indice] || '', 21);
          }
        }
      }
    };
    opciones.plugins = {
      legend: {
        display: true,
        position: 'bottom',
        labels: {
          color: GRIS,
          boxWidth: 10,
          boxHeight: 10,
          padding: 12,
          font: { size: 10.5, family: FUENTE }
        }
      },
      tooltip: Object.assign({}, tooltipBase, {
        callbacks: {
          label: function (contexto) {
            if (contexto.datasetIndex === 0) {
              return 'Ventas: ' + dinero(contexto.parsed.x);
            }
            return 'Acumulado: ' + porcentaje(contexto.parsed.x);
          }
        }
      })
    };

    return crear('grafico-categorias', {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [
          {
            type: 'bar',
            label: 'Ventas',
            data: ventas,
            backgroundColor: AZUL,
            borderRadius: 2,
            barPercentage: 0.72,
            categoryPercentage: 0.82
          },
          {
            type: 'line',
            label: '% acumulado',
            data: acumulados,
            xAxisID: 'x2',
            yAxisID: 'y',
            borderColor: TERRACOTA,
            backgroundColor: TERRACOTA,
            pointRadius: 2.5,
            pointBackgroundColor: TERRACOTA,
            borderWidth: 2,
            tension: 0
          }
        ]
      },
      options: opciones
    });
  }

  /* P3 — ventas por estado (con el porcentaje sobre cada barra) */

  function pluginPorcentajeBarras(filas) {
    return {
      id: 'porcentajeBarras',
      afterDatasetsDraw: function (chart) {
        var meta = chart.getDatasetMeta(0);
        if (!meta || !meta.data) return;
        /* Se decide en cada dibujo para que también acierte al redimensionar. */
        var estrecho = chart.width < 480;
        var area = chart.chartArea;
        var ctx = chart.ctx;
        ctx.save();
        ctx.fillStyle = GRIS;
        ctx.font = '600 10px ' + FUENTE;
        meta.data.forEach(function (barra, indice) {
          var fila = filas[indice];
          if (!fila || typeof fila.porcentaje !== 'number' || !isFinite(fila.porcentaje)) return;
          var texto = porcentaje(fila.porcentaje);
          var anchoTexto = ctx.measureText(texto).width;
          if (estrecho) {
            /* En pantallas angostas la etiqueta va en vertical para no chocar. */
            var xVertical = Math.min(Math.max(barra.x, area.left + 6), area.right - 6);
            ctx.save();
            ctx.translate(xVertical, Math.max(barra.y - 6, area.top + anchoTexto + 1));
            ctx.rotate(-Math.PI / 2);
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            ctx.fillText(texto, 0, 0);
            ctx.restore();
          } else {
            ctx.textAlign = 'center';
            ctx.textBaseline = 'bottom';
            var x = Math.min(
              Math.max(barra.x, area.left + anchoTexto / 2 + 2),
              area.right - anchoTexto / 2 - 2
            );
            ctx.fillText(texto, x, Math.max(barra.y - 6, area.top + 11));
          }
        });
        ctx.restore();
      }
    };
  }

  function estadosVentas(estados) {
    var filas = Array.isArray(estados) ? estados : [];
    var etiquetas = filas.map(function (fila) { return fila.estado; });
    var ventas = filas.map(function (fila) { return fila.ventas; });
    var maximo = ventas.reduce(function (max, valor) {
      return typeof valor === 'number' && valor > max ? valor : max;
    }, 0);

    var opciones = ejesBase();
    opciones.layout = { padding: { top: 6 } };
    opciones.scales.x = {
      grid: { display: false },
      border: { display: false },
      ticks: { color: AZUL, font: { size: 11, family: FUENTE }, autoSkip: false }
    };
    opciones.scales.y = {
      beginAtZero: true,
      suggestedMax: maximo > 0 ? maximo * 1.3 : undefined,
      grid: { color: REJILLA, drawTicks: false },
      border: { display: false },
      ticks: {
        color: GRIS,
        font: { size: 10, family: FUENTE },
        maxTicksLimit: 5,
        callback: function (valor) { return dineroCorto(valor); }
      }
    };
    opciones.plugins = {
      legend: { display: false },
      tooltip: Object.assign({}, tooltipBase, {
        callbacks: {
          label: function (contexto) {
            return 'Ventas: ' + dinero(contexto.parsed.y);
          },
          afterLabel: function (contexto) {
            var fila = filas[contexto.dataIndex];
            if (!fila) return '';
            return 'Clientes: ' + numero(fila.clientes);
          }
        }
      })
    };

    return crear('grafico-estados', {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [{
          label: 'Ventas',
          data: ventas,
          backgroundColor: AZUL,
          borderRadius: 3,
          maxBarThickness: 34
        }]
      },
      options: opciones,
      plugins: [pluginPorcentajeBarras(filas)]
    });
  }

  /* P4 — tipos de pago (anillo) */
  function pagosAnillo(pagos, etiquetasPago) {
    var filas = Array.isArray(pagos) ? pagos : [];
    var etiquetas = filas.map(function (fila) {
      return etiquetasPago[fila.tipo_pago] || fila.tipo_pago;
    });
    var valores = filas.map(function (fila) { return fila.porcentaje; });
    var pedidos = filas.map(function (fila) { return fila.pedidos; });

    return crear('grafico-pagos', {
      type: 'doughnut',
      data: {
        labels: etiquetas,
        datasets: [{
          data: valores,
          backgroundColor: [AZUL, TERRACOTA, VERDE, GRIS, GRIS_CLARO],
          borderColor: '#FFFFFF',
          borderWidth: 2,
          hoverOffset: 2
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        cutout: '58%',
        plugins: {
          legend: { display: false },
          tooltip: Object.assign({}, tooltipBase, {
            callbacks: {
              label: function (contexto) {
                return porcentaje(contexto.parsed) + ' de los pedidos';
              },
              afterLabel: function (contexto) {
                return numero(pedidos[contexto.dataIndex]) + ' pedidos';
              }
            }
          })
        }
      }
    });
  }

  /* P5 — días de entrega y porcentaje tardío por mes */
  function entregaPorMes(serie) {
    var filas = Array.isArray(serie) ? serie : [];
    var etiquetas = filas.map(function (fila) { return etiquetaMes(fila, MESES_CORTOS); });
    var dias = filas.map(function (fila) {
      return typeof fila.dias_promedio === 'number' ? fila.dias_promedio : null;
    });
    var tardios = filas.map(function (fila) {
      return typeof fila.porcentaje_tardio === 'number' ? fila.porcentaje_tardio : null;
    });

    var maximoTardio = tardios.reduce(function (maximo, valor) {
      return valor !== null && valor > maximo ? valor : maximo;
    }, 0);

    return crear('grafico-entrega', {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [
          {
            type: 'bar',
            label: 'Días promedio',
            data: dias,
            backgroundColor: AZUL,
            borderRadius: 2,
            maxBarThickness: 26,
            yAxisID: 'y'
          },
          {
            type: 'line',
            label: '% tardías',
            data: tardios,
            borderColor: TERRACOTA,
            backgroundColor: TERRACOTA,
            pointRadius: 2.5,
            pointBackgroundColor: TERRACOTA,
            borderWidth: 2,
            tension: 0.2,
            spanGaps: false,
            yAxisID: 'y2'
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            display: true,
            position: 'bottom',
            labels: {
              color: GRIS,
              boxWidth: 10,
              boxHeight: 10,
              padding: 12,
              font: { size: 10.5, family: FUENTE }
            }
          },
          tooltip: Object.assign({}, tooltipBase, {
            callbacks: {
              label: function (contexto) {
                if (contexto.datasetIndex === 0) {
                  return contexto.parsed.y === null ? 'Días promedio: sin datos' : 'Días promedio: ' + formatoDosDecimales.format(contexto.parsed.y);
                }
                return contexto.parsed.y === null ? 'Tardías: sin datos' : 'Tardías: ' + porcentaje(contexto.parsed.y);
              },
              afterBody: function (elementos) {
                var fila = filas[elementos[0].dataIndex];
                if (!fila) return '';
                return 'Pedidos medidos: ' + numero(fila.pedidos_medidos);
              }
            }
          })
        },
        scales: {
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: GRIS,
              maxRotation: 0,
              autoSkip: true,
              maxTicksLimit: 8,
              font: { size: 10, family: FUENTE }
            }
          },
          y: {
            beginAtZero: true,
            grid: { color: REJILLA, drawTicks: false },
            border: { display: false },
            ticks: {
              color: GRIS,
              font: { size: 10, family: FUENTE },
              callback: function (valor) { return formatoUnDecimal.format(valor) + ' d'; }
            }
          },
          y2: {
            position: 'right',
            beginAtZero: true,
            suggestedMax: Math.max(10, Math.ceil(maximoTardio * 1.2)),
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: TERRACOTA,
              font: { size: 10, family: FUENTE },
              callback: function (valor) { return valor + ' %'; }
            }
          }
        }
      }
    });
  }

  /* P6 — distribución de calificaciones */
  function satisfaccion(bloque) {
    var datos = bloque && Array.isArray(bloque.distribucion) ? bloque.distribucion : [];
    var etiquetas = datos.map(function (fila) {
      return fila.calificacion === 1 ? '1 estrella' : fila.calificacion + ' estrellas';
    });
    var pedidos = datos.map(function (fila) { return fila.pedidos; });
    var total = pedidos.reduce(function (suma, valor) { return suma + (valor || 0); }, 0);

    var opciones = ejesBase();
    opciones.scales.y = {
      beginAtZero: true,
      grid: { color: REJILLA, drawTicks: false },
      border: { display: false },
      ticks: {
        color: GRIS,
        font: { size: 10, family: FUENTE },
        maxTicksLimit: 5,
        callback: function (valor) { return numero(valor); }
      }
    };
    opciones.plugins = {
      legend: { display: false },
      tooltip: Object.assign({}, tooltipBase, {
        callbacks: {
          label: function (contexto) {
            return numero(contexto.parsed.y) + ' pedidos';
          },
          afterLabel: function (contexto) {
            if (!total) return '';
            return porcentaje((contexto.parsed.y / total) * 100) + ' del total calificado';
          }
        }
      })
    };

    return crear('grafico-satisfaccion', {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [{
          data: pedidos,
          backgroundColor: [TERRACOTA, '#C97A5A', GRIS_CLARO, AZUL, VERDE],
          borderRadius: 3,
          maxBarThickness: 42
        }]
      },
      options: opciones
    });
  }

  if (window.Chart) {
    window.Chart.defaults.font.family = FUENTE;
    window.Chart.defaults.font.size = 11;
    window.Chart.defaults.color = GRIS;
  }

  window.TableroGraficos = {
    disponible: disponible,
    ventasPorMes: ventasPorMes,
    categoriasPareto: categoriasPareto,
    estadosVentas: estadosVentas,
    pagosAnillo: pagosAnillo,
    entregaPorMes: entregaPorMes,
    satisfaccion: satisfaccion,
    destruir: destruir,
    destruirTodos: destruirTodos
  };
})();
