// ----------------------------------------------------------------------------
// Configuración de visualización del mapa
// ----------------------------------------------------------------------------
// mapScale: píxeles por metro.  mapNedOffset: posición NED del centro de la imagen.
// Ambos se actualizan desde map_scales.json vía /api/map-config al cambiar de mapa.
let mapScale = 2.5;
let mapNedOffset = { x: 0, y: 0 };
let mapConfigs = {};        // datos cargados desde /api/map-config
let currentMapFile = '';    // nombre del archivo de mapa activo
let mapCenter = { x: 0, y: 0 };

let activeManifest = null;
let originalManifestString = ''; // Para control de cambios (dirty state)
let savedManifests = [];
let manifestToDeleteFilename = ''; // Temp para guardar el nombre del archivo a eliminar
// Elementos del DOM
const elSavedList = document.getElementById('saved-manifests-list');
const elJsonEditor = document.getElementById('json-viewer-textarea'); // Se sincroniza con el visor del modal
const elBtnSave = document.getElementById('btn-save'); // Botón guardar en el Header
const elToast = document.getElementById('toast');
const elHoverX = document.getElementById('hover-x');
const elHoverY = document.getElementById('hover-y');
const elBtnResetMap = document.getElementById('btn-reset-map');
const elMapSelector = document.getElementById('map-selector');
const elLegendMapName = document.getElementById('legend-map-name');

// Modal Visor JSON
const elModalJsonViewer = document.getElementById('modal-json-viewer');
const elJsonViewerTextarea = document.getElementById('json-viewer-textarea');
const elBtnCloseJsonViewer = document.getElementById('btn-close-json-viewer');

// Elementos de navegación del Sidebar
const elViewManifestsList = document.getElementById('view-manifests-list');
const elViewWaypointsDetail = document.getElementById('view-waypoints-detail');
const elActiveMissionTitle = document.getElementById('active-mission-title');
const elActiveWaypointList = document.getElementById('active-waypoint-list');
const elBtnBackManifests = document.getElementById('btn-back-manifests');
const elBtnNewManifest = document.getElementById('btn-new-manifest');
const elBtnLaunchMission = document.getElementById('btn-launch-mission');
const elQuickstartCard = document.getElementById('quickstart-card');
const elMapCard = document.getElementById('map-card');

const elBtnClearRoute = document.getElementById('btn-clear-route');

// Toggle JSON
const elBtnToggleJson = document.getElementById('btn-toggle-json');
const elDashboardWorkspace = document.getElementById('dashboard-workspace');

// Modales y Nuevo Manifiesto con Mapa
const elModalNewMission = document.getElementById('modal-new-mission');
const elNewMissionId = document.getElementById('new-mission-id');
const elNewMissionMap = document.getElementById('new-mission-map');
const elBtnModalCreate = document.getElementById('btn-modal-create');
const elBtnModalCancelCreate = document.getElementById('btn-modal-cancel-create');

// Modales
const elModalSaveConfirm = document.getElementById('modal-save-confirm');
const elBtnModalSave = document.getElementById('btn-modal-save');
const elBtnModalDiscard = document.getElementById('btn-modal-discard');
const elBtnModalCancelSave = document.getElementById('btn-modal-cancel-save');

const elModalDeleteConfirm = document.getElementById('modal-delete-confirm');
const elDeleteManifestName = document.getElementById('delete-manifest-name');
const elBtnModalDeleteConfirm = document.getElementById('btn-modal-delete-confirm');
const elBtnModalDeleteCancel = document.getElementById('btn-modal-delete-cancel');

// Canvas setup
const canvas = document.getElementById('route-canvas');
const ctx = canvas.getContext('2d');
const mapImage = document.getElementById('map-image');

// ----------------------------------------------------------------------------
// Inicialización
// ----------------------------------------------------------------------------
window.addEventListener('load', () => {
    resizeCanvas();
    loadSavedManifests();
    loadMapConfig().then(() => loadAvailableMaps());
    setupModalListeners();
    setupNewManifestListener();
    setupInteractiveControls();
});

window.addEventListener('resize', () => {
    resizeCanvas();
    centerMapInViewport();
});

mapImage.addEventListener('load', () => {
    resizeCanvas();
    centerMapInViewport();
});

function resizeCanvas() {
    const naturalWidth = mapImage.naturalWidth || 1000;
    const naturalHeight = mapImage.naturalHeight || 1000;
    
    canvas.width = naturalWidth;
    canvas.height = naturalHeight;
    canvas.style.width = naturalWidth + 'px';
    canvas.style.height = naturalHeight + 'px';
    canvas.style.left = '0px';
    canvas.style.top = '0px';
    
    mapCenter.x = naturalWidth / 2;
    mapCenter.y = naturalHeight / 2;
    drawRoute();
}

function centerMapInViewport() {
    const container = document.getElementById('map-container');
    if (!container) return;
    
    const naturalWidth = mapImage.naturalWidth || 1000;
    const naturalHeight = mapImage.naturalHeight || 1000;
    
    container.scrollLeft = (naturalWidth - container.clientWidth) / 2;
    container.scrollTop = (naturalHeight - container.clientHeight) / 2;
}

// ----------------------------------------------------------------------------
// Control de Dirty State (Cambios sin guardar)
// ----------------------------------------------------------------------------
function isDirty() {
    if (!activeManifest) return false;
    return JSON.stringify(activeManifest) !== originalManifestString;
}

function updateOriginalState() {
    if (activeManifest) {
        originalManifestString = JSON.stringify(activeManifest);
    } else {
        originalManifestString = '';
    }
}

// ----------------------------------------------------------------------------
// Conversión de Coordenadas (NED -> Pixels y viceversa)
// mapNedOffset: coordenadas NED que corresponden al CENTRO de la imagen.
// ----------------------------------------------------------------------------
function nedToCanvas(nedX, nedY) {
    return {
        x: mapCenter.x + (nedY - mapNedOffset.y) * mapScale,
        y: mapCenter.y - (nedX - mapNedOffset.x) * mapScale
    };
}

function canvasToNed(canvasX, canvasY) {
    return {
        x: mapNedOffset.x + (mapCenter.y - canvasY) / mapScale,
        y: mapNedOffset.y + (canvasX - mapCenter.x) / mapScale
    };
}

// ----------------------------------------------------------------------------
// Dibujar Ruta en Canvas
// ----------------------------------------------------------------------------
function drawRoute() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    
    if (!activeManifest || !activeManifest.waypoints || activeManifest.waypoints.length === 0) {
        return;
    }

    const wps = activeManifest.waypoints;

    // 1. Dibujar punto de inicio / Home (primer waypoint, en amarillo)
    const homeWp = wps[0];
    const homePos = nedToCanvas(homeWp.x, homeWp.y);
    ctx.beginPath();
    ctx.arc(homePos.x, homePos.y, 8, 0, 2 * Math.PI);
    ctx.fillStyle = '#FFB74D';
    ctx.shadowBlur = 6;
    ctx.shadowColor = '#FFB74D';
    ctx.fill();
    ctx.shadowBlur = 0;

    ctx.font = 'bold 10px Inter';
    ctx.fillStyle = '#FFB74D';
    ctx.fillText(`${homeWp.label || 'START'} (${homeWp.x.toFixed(1)}, ${homeWp.y.toFixed(1)})`, homePos.x + 12, homePos.y + 4);

    // 2. Dibujar líneas de trayectoria si hay más de 1 waypoint
    if (wps.length > 1) {
        ctx.beginPath();
        ctx.moveTo(homePos.x, homePos.y);

        for (let i = 1; i < wps.length; i++) {
            const pos = nedToCanvas(wps[i].x, wps[i].y);
            ctx.lineTo(pos.x, pos.y);
        }

        ctx.strokeStyle = '#03DAC6';
        ctx.lineWidth = 3;
        ctx.setLineDash([5, 5]);
        ctx.shadowBlur = 4;
        ctx.shadowColor = '#03DAC6';
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.shadowBlur = 0;
    }

    // 3. Dibujar Waypoints restantes (nodos azules, a partir del índice 1).
    //    Los puntos de paso del plan VLM (planned_via) van chicos y en rosa.
    for (let i = 1; i < wps.length; i++) {
        const wp = wps[i];
        const pos = nedToCanvas(wp.x, wp.y);

        if (wp.planned_via) {
            ctx.beginPath();
            ctx.arc(pos.x, pos.y, 4, 0, 2 * Math.PI);
            ctx.fillStyle = '#F48FB1';
            ctx.fill();
            ctx.strokeStyle = '#000000';
            ctx.lineWidth = 1;
            ctx.stroke();
            ctx.font = '9px JetBrains Mono';
            ctx.fillStyle = '#F48FB1';
            ctx.fillText(wp.label || 'VIA', pos.x + 7, pos.y - 4);
            continue;
        }

        ctx.beginPath();
        ctx.arc(pos.x, pos.y, 6, 0, 2 * Math.PI);
        ctx.fillStyle = '#BB86FC';
        ctx.shadowBlur = 5;
        ctx.shadowColor = '#BB86FC';
        ctx.fill();
        ctx.shadowBlur = 0;

        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        ctx.font = 'bold 11px Inter';
        ctx.fillStyle = '#ffffff';
        const label = wp.label ? `${i + 1}: ${wp.label}` : `WP #${i + 1}`;
        ctx.fillText(label, pos.x + 10, pos.y - 6);

        ctx.font = '9px JetBrains Mono';
        ctx.fillStyle = '#BB86FC';
        ctx.fillText(`[${wp.x.toFixed(1)}, ${wp.y.toFixed(1)}, ${wp.z.toFixed(1)}]`, pos.x + 10, pos.y + 6);
    }
}

// ----------------------------------------------------------------------------
// Interacciones del Mapa
// ----------------------------------------------------------------------------
canvas.addEventListener('mousemove', (e) => {
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    
    const ned = canvasToNed(x, y);
    elHoverX.textContent = ned.x.toFixed(1);
    elHoverY.textContent = ned.y.toFixed(1);
});

canvas.addEventListener('click', (e) => {
    if (!activeManifest) return;
    
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const ned = canvasToNed(x, y);
    
    let zVal = -10.0;
    if (activeManifest.waypoints && activeManifest.waypoints.length > 0) {
        zVal = activeManifest.waypoints[activeManifest.waypoints.length - 1].z;
    } else if (activeManifest.rules_of_engagement && activeManifest.rules_of_engagement.min_altitude_m !== undefined) {
        zVal = activeManifest.rules_of_engagement.min_altitude_m;
    }
    
    const clickedPt = {
        x: Math.round(ned.x * 10) / 10,
        y: Math.round(ned.y * 10) / 10,
        z: zVal,
        label: ''
    };
    
    if (!activeManifest.waypoints) {
        activeManifest.waypoints = [];
    }
    // Etiqueta única: el plan de ruta asocia los puntos de paso a la etiqueta del destino.
    const usedLabels = new Set(activeManifest.waypoints.map(w => w.label));
    let n = activeManifest.waypoints.filter(w => !w.planned_via).length + 1;
    while (usedLabels.has(`WP_${n}`)) n++;
    clickedPt.label = `WP_${n}`;
    activeManifest.waypoints.push(clickedPt);
    showToast(`Waypoint #${activeManifest.waypoints.length} añadido a la trayectoria.`, 'success');
    
    syncManifestToEditor();
});

elBtnResetMap.addEventListener('click', () => {
    centerMapInViewport();
});

// ----------------------------------------------------------------------------
// Gestión del Editor JSON y Sincronización
// ----------------------------------------------------------------------------
function syncManifestToEditor() {
    if (activeManifest) {
        elJsonEditor.value = JSON.stringify(activeManifest, null, 2);
        elBtnSave.disabled = false;
    } else {
        elJsonEditor.value = '';
        elBtnSave.disabled = true;
    }
    renderWaypointList();
    drawRoute();
}

// ----------------------------------------------------------------------------
// Render del listado de Waypoints en el Sidebar
// ----------------------------------------------------------------------------
function renderWaypointList() {
    if (!activeManifest || !activeManifest.waypoints) {
        elActiveWaypointList.innerHTML = `<div class="list-placeholder">No hay puntos.</div>`;
        return;
    }

    const wps = activeManifest.waypoints;
    if (wps.length === 0) {
        elActiveWaypointList.innerHTML = `<div class="list-placeholder">No hay puntos.</div>`;
        return;
    }

    elActiveWaypointList.innerHTML = '';
    wps.forEach((wp, idx) => {
        const item = document.createElement('div');
        item.className = wp.planned_via ? 'waypoint-item via-item' : 'waypoint-item';
        if (wp.planned_via) item.title = 'Punto de paso insertado por el plan de ruta del VLM (se recalcula en cada lanzamiento).';

        item.innerHTML = `
            <div class="waypoint-item-info">
                <span class="waypoint-item-title">${wp.label ? `${idx+1}: ${wp.label}` : `WP #${idx+1}`}</span>
                <span class="waypoint-item-coords">N:${wp.x.toFixed(1)} E:${wp.y.toFixed(1)}</span>
                <div class="waypoint-alt-edit" style="display: flex; align-items: center; gap: 0.2rem; margin-top: 0.2rem;">
                    <label style="font-size: 0.75rem; color: var(--text-muted);">Alt:</label>
                    <input type="number" class="wp-alt-input" value="${wp.z}" step="0.5" style="width: 55px; background: rgba(0,0,0,0.4); border: 1px solid var(--border-color); color: var(--text-main); border-radius: 4px; padding: 0.1rem 0.3rem; font-size: 0.75rem; font-family: inherit;">
                    <span style="font-size: 0.75rem; color: var(--text-muted);">m</span>
                </div>
            </div>
            <div class="waypoint-actions">
                <button class="btn-mini btn-up" title="Subir" ${idx === 0 ? 'disabled' : ''}>
                    <i class="fa-solid fa-chevron-up"></i>
                </button>
                <button class="btn-mini btn-down" title="Bajar" ${idx === wps.length - 1 ? 'disabled' : ''}>
                    <i class="fa-solid fa-chevron-down"></i>
                </button>
                <button class="btn-mini btn-delete" title="Eliminar">
                    <i class="fa-solid fa-xmark"></i>
                </button>
            </div>
        `;

        const altInput = item.querySelector('.wp-alt-input');
        altInput.addEventListener('change', (e) => {
            const val = parseFloat(e.target.value);
            if (!isNaN(val)) {
                wp.z = val;
                syncManifestToEditor();
            }
        });

        item.querySelector('.btn-up').addEventListener('click', (e) => {
            e.stopPropagation();
            swapWaypoints(idx, idx - 1);
        });

        item.querySelector('.btn-down').addEventListener('click', (e) => {
            e.stopPropagation();
            swapWaypoints(idx, idx + 1);
        });

        item.querySelector('.btn-delete').addEventListener('click', (e) => {
            e.stopPropagation();
            deleteWaypoint(idx);
        });

        elActiveWaypointList.appendChild(item);
    });
}

function swapWaypoints(idxA, idxB) {
    if (!activeManifest) return;
    const wps = activeManifest.waypoints;
    const temp = wps[idxA];
    wps[idxA] = wps[idxB];
    wps[idxB] = temp;
    syncManifestToEditor();
}

function deleteWaypoint(idx) {
    if (!activeManifest) return;
    activeManifest.waypoints.splice(idx, 1);
    syncManifestToEditor();
    showToast(`Waypoint #${idx + 1} eliminado de la trayectoria`, 'warning');
}

// ----------------------------------------------------------------------------
// Carga y Visualización de Manifiestos
// ----------------------------------------------------------------------------
function loadActiveManifest(manifest) {
    activeManifest = manifest;
    updateOriginalState();

    elActiveMissionTitle.textContent = manifest.mission_id;

    // Cargar mapa correspondiente (por defecto map.png si no tiene)
    const mapFile = manifest.map || "map.png";
    mapImage.src = `/maps/${mapFile}`;
    elMapSelector.value = mapFile;
    elLegendMapName.textContent = mapFile;
    applyMapConfig(mapFile);

    elViewManifestsList.classList.add('hidden');
    elViewWaypointsDetail.classList.remove('hidden');
    elQuickstartCard.classList.add('hidden');
    elMapCard.classList.remove('hidden');

    syncManifestToEditor();
    elBtnResetMap.click();
}

// Retroceder al listado general
elBtnBackManifests.addEventListener('click', () => {
    if (isDirty()) {
        elModalSaveConfirm.classList.remove('hidden');
    } else {
        goBackToManifestsList();
    }
});

function goBackToManifestsList() {
    activeManifest = null;
    updateOriginalState();

    elViewWaypointsDetail.classList.add('hidden');
    elViewManifestsList.classList.remove('hidden');
    elMapCard.classList.add('hidden');
    elQuickstartCard.classList.remove('hidden');

    elJsonEditor.value = '';
    elBtnSave.disabled = true;
    
    loadSavedManifests();
    drawRoute();
}

// ----------------------------------------------------------------------------
let availableMaps = [];

async function loadMapConfig() {
    try {
        const response = await fetch('/api/map-config');
        if (response.ok) {
            mapConfigs = await response.json();
        }
    } catch (err) {
        console.error('Error cargando configuración de mapas:', err);
    }
}

const DEFAULT_MAP_SCALE = 5.0;

function applyMapConfig(mapFile) {
    currentMapFile = mapFile;
    const cfg = mapConfigs[mapFile];
    if (cfg) {
        mapScale = cfg.scale;
        mapNedOffset = cfg.ned_offset ? { x: cfg.ned_offset.x, y: cfg.ned_offset.y } : { x: 0, y: 0 };
    } else {
        mapScale = DEFAULT_MAP_SCALE;
        mapNedOffset = { x: 0, y: 0 };
    }
    syncScaleInput();
    drawRoute();
}

function syncScaleInput() {
    const inp = document.getElementById('map-scale-input');
    const offX = document.getElementById('map-ned-offset-x');
    const offY = document.getElementById('map-ned-offset-y');
    if (inp) inp.value = mapScale;
    if (offX) offX.value = mapNedOffset.x;
    if (offY) offY.value = mapNedOffset.y;
}

async function saveCurrentMapConfig() {
    if (!currentMapFile) return;
    const existing = mapConfigs[currentMapFile] || {};
    mapConfigs[currentMapFile] = {
        ...existing,
        scale: mapScale,
        ned_offset: { x: mapNedOffset.x, y: mapNedOffset.y }
    };
    try {
        await fetch('/api/map-config', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ config: mapConfigs })
        });
        showToast(`Escala de "${currentMapFile}" guardada (${mapScale} px/m).`, 'success');
    } catch (err) {
        showToast('Error al guardar la configuración del mapa.', 'error');
    }
}

async function loadAvailableMaps() {
    try {
        const response = await fetch('/api/maps');
        if (!response.ok) return;
        availableMaps = await response.json();

        // Llenar selectores de mapas (modal y cabecera del mapa)
        elNewMissionMap.innerHTML = '';
        elMapSelector.innerHTML = '';
        availableMaps.forEach(mapFile => {
            const opt = document.createElement('option');
            opt.value = mapFile;
            opt.textContent = mapFile;
            elNewMissionMap.appendChild(opt.cloneNode(true));
            elMapSelector.appendChild(opt);
        });
    } catch (err) {
        console.error('Error cargando mapas disponibles:', err);
    }
}

function setupNewManifestListener() {
    elBtnNewManifest.addEventListener('click', () => {
        if (isDirty()) {
            if (!confirm("Tenés cambios sin guardar en la misión actual. ¿Deseás continuar e iniciar una nueva misión vacía?")) {
                return;
            }
        }
        
        // Reiniciar campos y abrir modal
        elNewMissionId.value = 'NUEVA_MISION_' + (savedManifests.length + 1);
        elModalNewMission.classList.remove('hidden');
    });

    elBtnModalCancelCreate.addEventListener('click', () => {
        elModalNewMission.classList.add('hidden');
    });

    elBtnModalCreate.addEventListener('click', () => {
        const newId = elNewMissionId.value.trim();
        if (!newId) {
            showToast("ID de misión inválido.", "error");
            return;
        }

        const mapFile = elNewMissionMap.value;
        if (!mapFile) {
            showToast("Debes seleccionar un mapa.", "error");
            return;
        }

        const newManifest = {
            mission_id: newId.toUpperCase().replace(/[^A-Z0-9_]/g, '_'),
            summary: "Manifiesto de vuelo vacío creado manualmente.",
            waypoints: [],
            rules_of_engagement: {
                ignore_objects: ["person", "car"],
                return_to_launch_battery_threshold: 20.0,
                max_speed_mps: 5.0,
                min_altitude_m: -10.0
            },
            map: mapFile
        };

        elModalNewMission.classList.add('hidden');
        loadActiveManifest(newManifest);
        showToast(`Manifiesto vacío ${newManifest.mission_id} creado con el mapa ${mapFile}. ¡Hacé click en la carta satelital para agregar puntos!`, 'success');
    });
}

// ----------------------------------------------------------------------------
// Ventanas Modales de Confirmación
// ----------------------------------------------------------------------------
function setupModalListeners() {
    // 1. Modal Confirmación de Guardado
    elBtnModalSave.addEventListener('click', async () => {
        elModalSaveConfirm.classList.add('hidden');
        await saveManifestAction();
        goBackToManifestsList();
    });

    elBtnModalDiscard.addEventListener('click', () => {
        elModalSaveConfirm.classList.add('hidden');
        goBackToManifestsList();
    });

    elBtnModalCancelSave.addEventListener('click', () => {
        elModalSaveConfirm.classList.add('hidden');
    });

    // 2. Modal Confirmación de Eliminación
    elBtnModalDeleteConfirm.addEventListener('click', async () => {
        elModalDeleteConfirm.classList.add('hidden');
        if (!manifestToDeleteFilename) return;
        
        try {
            const response = await fetch(`/api/manifests/${manifestToDeleteFilename}`, {
                method: 'DELETE'
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || 'Error al eliminar.');
            }
            
            showToast(`Manifiesto eliminado con éxito.`, 'success');
            
            // Si el que eliminamos era el que estaba cargado, volver atrás
            if (activeManifest && activeManifest.mission_id.toLowerCase() === manifestToDeleteFilename.replace('.json', '')) {
                goBackToManifestsList();
            } else {
                loadSavedManifests();
            }
        } catch (err) {
            console.error(err);
            showToast(err.message, 'error');
        } finally {
            manifestToDeleteFilename = '';
        }
    });

    elBtnModalDeleteCancel.addEventListener('click', () => {
        elModalDeleteConfirm.classList.add('hidden');
        manifestToDeleteFilename = '';
    });
}

// ----------------------------------------------------------------------------
// API de Guardado
// ----------------------------------------------------------------------------
elBtnSave.addEventListener('click', async () => {
    await saveManifestAction();
});

async function saveManifestAction() {
    if (!activeManifest) return;
    
    elBtnSave.disabled = true;
    try {
        const response = await fetch('/api/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ manifest: activeManifest })
        });
        
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail || 'Error al guardar.');
        }
        
        showToast(`Manifiesto ${data.filename} guardado con éxito.`, 'success');
        activeManifest = data.manifest;
        updateOriginalState(); 
        
    } catch (err) {
        console.error(err);
        showToast(err.message, 'error');
    } finally {
        elBtnSave.disabled = false;
    }
}

// ----------------------------------------------------------------------------
// Listar Manifiestos
// ----------------------------------------------------------------------------
async function loadSavedManifests() {
    try {
        const response = await fetch('/api/manifests');
        if (!response.ok) return;
        
        savedManifests = await response.json();
        renderSavedList();
    } catch (err) {
        console.error('Error cargando manifiestos guardados:', err);
    }
}

function renderSavedList() {
    if (savedManifests.length === 0) {
        elSavedList.innerHTML = `<div class="list-placeholder">No hay misiones cargadas.</div>`;
        return;
    }
    
    elSavedList.innerHTML = '';
    savedManifests.forEach(item => {
        const wrapper = document.createElement('div');
        wrapper.style.position = 'relative';
        
        const button = document.createElement('button');
        button.className = 'manifest-item';
        if (activeManifest && activeManifest.mission_id === item.manifest.mission_id) {
            button.className += ' active';
        }
        
        button.innerHTML = `
            <i class="fa-solid fa-route"></i>
            <div class="manifest-item-info">
                <span class="manifest-item-name">${item.manifest.mission_id}</span>
                <span class="manifest-item-desc">${item.manifest.summary || 'Sin descripción.'}</span>
            </div>
        `;
        
        // Botón de eliminar
        const deleteBtn = document.createElement('button');
        deleteBtn.className = 'manifest-item-delete';
        deleteBtn.title = 'Eliminar Manifiesto';
        deleteBtn.innerHTML = `<i class="fa-solid fa-trash-can"></i>`;
        
        deleteBtn.addEventListener('click', (e) => {
            e.stopPropagation(); // Detener propagación para no abrir el manifiesto
            manifestToDeleteFilename = item.filename;
            elDeleteManifestName.textContent = item.manifest.mission_id;
            elModalDeleteConfirm.classList.remove('hidden');
        });
        
        button.addEventListener('click', () => {
            loadActiveManifest(item.manifest);
            showToast(`Cargada la misión ${activeManifest.mission_id}`, 'success');
        });
        
        wrapper.appendChild(button);
        wrapper.appendChild(deleteBtn);
        elSavedList.appendChild(wrapper);
    });
}

// ----------------------------------------------------------------------------
// Sistema de Notificaciones Toast
// ----------------------------------------------------------------------------
let toastTimeout = null;
function showToast(message, type = 'info') {
    elToast.className = 'toast';
    elToast.classList.add(`toast-${type}`);
    
    const icon = elToast.querySelector('i');
    if (type === 'success') {
        icon.className = 'toast-icon fa-solid fa-circle-check';
    } else if (type === 'error') {
        icon.className = 'toast-icon fa-solid fa-circle-xmark';
    } else {
        icon.className = 'toast-icon fa-solid fa-circle-info';
    }
    
    elToast.querySelector('.toast-message').textContent = message;
    
    clearTimeout(toastTimeout);
    toastTimeout = setTimeout(() => {
        elToast.classList.add('hidden');
    }, 4000);
}

// ----------------------------------------------------------------------------
// Rediseño: Inicializar Controles Interactivos de Pestañas y Modos
// ----------------------------------------------------------------------------
function setupInteractiveControls() {
    // 1. Limpiar Trayectoria
    elBtnClearRoute.addEventListener('click', () => {
        if (!activeManifest) return;
        activeManifest.waypoints = [];
        syncManifestToEditor();
        showToast('Se han eliminado todos los puntos de la trayectoria.', 'warning');
    });

    // 4. Mostrar/Ocultar Editor JSON (Modal Read-only)
    elBtnToggleJson.addEventListener('click', () => {
        if (!activeManifest) {
            showToast('No hay una misión activa para mostrar.', 'error');
            return;
        }
        elJsonViewerTextarea.value = JSON.stringify(activeManifest, null, 2);
        elModalJsonViewer.classList.remove('hidden');
    });

    elBtnCloseJsonViewer.addEventListener('click', () => {
        elModalJsonViewer.classList.add('hidden');
    });

    // 5. Selector de Mapas Global
    elMapSelector.addEventListener('change', () => {
        const selectedMap = elMapSelector.value;
        mapImage.src = `/maps/${selectedMap}`;
        elLegendMapName.textContent = selectedMap;
        applyMapConfig(selectedMap);
        if (activeManifest) {
            activeManifest.map = selectedMap;
            syncManifestToEditor();
        } else {
            resizeCanvas();
        }
        showToast(`Mapa cambiado a: ${selectedMap}`, 'success');
    });

    // 7. Controles de escala por mapa
    const elScaleInput = document.getElementById('map-scale-input');
    const elOffsetX = document.getElementById('map-ned-offset-x');
    const elOffsetY = document.getElementById('map-ned-offset-y');
    const elBtnSaveScale = document.getElementById('btn-save-scale');

    if (elScaleInput) {
        elScaleInput.addEventListener('input', () => {
            const v = parseFloat(elScaleInput.value);
            if (v > 0) { mapScale = v; drawRoute(); }
        });
    }
    if (elOffsetX) {
        elOffsetX.addEventListener('input', () => {
            const v = parseFloat(elOffsetX.value);
            if (!isNaN(v)) { mapNedOffset.x = v; drawRoute(); }
        });
    }
    if (elOffsetY) {
        elOffsetY.addEventListener('input', () => {
            const v = parseFloat(elOffsetY.value);
            if (!isNaN(v)) { mapNedOffset.y = v; drawRoute(); }
        });
    }
    if (elBtnSaveScale) {
        elBtnSaveScale.addEventListener('click', saveCurrentMapConfig);
    }

    // 6. Lanzamiento de Misión (con plan de ruta VLM previo, opcional)
    loadRoutePlanConfig();
    refreshMissionStatus();
    elBtnStopMission.addEventListener('click', stopMission);
    elBtnCloseLaunchProgress.addEventListener('click', () => {
        elModalLaunchProgress.classList.add('hidden');
    });

    elBtnLaunchMission.addEventListener('click', async () => {
        if (!activeManifest) {
            showToast('No hay una misión activa para lanzar.', 'error');
            return;
        }
        if (!activeManifest.waypoints || activeManifest.waypoints.length === 0) {
            showToast('La misión no tiene waypoints.', 'error');
            return;
        }

        elBtnLaunchMission.disabled = true;
        const withPlan = elChkRoutePlan.checked;
        const ownWps = activeManifest.waypoints.filter(w => !w.planned_via).length;
        openLaunchProgress();

        try {
            // Un solo dron: no planificar ni lanzar si ya hay una misión en vuelo.
            const running = await refreshMissionStatus();
            if (running.length) {
                setStep('plan', 'skipped');
                setStep('map', 'skipped');
                setStep('launch', 'failed');
                const msg = `Ya hay una misión en vuelo (${running.join(', ')}). Detenela antes de lanzar otra.`;
                logLine(msg);
                finishLaunchProgress(`Misión no lanzada. ${msg}`, true);
                return;
            }

            // Paso 1-2: plan de ruta con el VLM y actualización del mapa
            if (withPlan && ownWps >= 2) {
                setStep('plan', 'active');
                const ok = await runRoutePlan();
                if (!ok) {
                    finishLaunchProgress(`Misión no lanzada. ${elLaunchStatus.textContent}`, true);
                    return;
                }
                setStep('plan', 'done');
                setStep('map', 'done');
            } else {
                setStep('plan', 'skipped');
                setStep('map', 'skipped');
                if (withPlan) logLine('Plan de ruta omitido: hacen falta al menos dos waypoints.');
            }

            // Paso 3: lanzamiento
            setStep('launch', 'active');
            setLaunchStatus('Guardando el manifiesto y lanzando la misión en AirSim (despegue y lazo táctico)...');
            const response = await fetch('/api/launch', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ manifest: activeManifest })
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || 'Error al lanzar la misión.');
            }
            if (data.manifest) {
                activeManifest = data.manifest;
                updateOriginalState();
                syncManifestToEditor();
            }
            setStep('launch', 'done');
            finishLaunchProgress(data.message, false);
            showToast(data.message, 'success');
            refreshMissionStatus();
        } catch (err) {
            console.error(err);
            setStep('launch', 'failed');
            logLine(err.message);
            finishLaunchProgress(err.message, true);
            showToast(err.message, 'error');
        } finally {
            elBtnLaunchMission.disabled = false;
        }
    });
}

// ----------------------------------------------------------------------------
// Plan de ruta con VLM y ventana de preparación de la misión
// ----------------------------------------------------------------------------
const elChkRoutePlan = document.getElementById('chk-route-plan');
const elModalLaunchProgress = document.getElementById('modal-launch-progress');
const elLaunchProgressTitle = document.getElementById('launch-progress-title');
const elLaunchStatus = document.getElementById('launch-status');
const elLaunchLog = document.getElementById('launch-log');
const elLaunchProgressFill = document.getElementById('launch-progress-fill');
const elBtnCloseLaunchProgress = document.getElementById('btn-close-launch-progress');

// ----------------------------------------------------------------------------
// Misión en vuelo: estado y detención
// ----------------------------------------------------------------------------
const elMissionRunningBar = document.getElementById('mission-running-bar');
const elMissionRunningId = document.getElementById('mission-running-id');
const elBtnStopMission = document.getElementById('btn-stop-mission');
let statusTimer = null;

// Consulta /api/status, muestra u oculta la barra "En vuelo" y sigue consultando
// cada 3 s mientras haya una misión en vuelo. Devuelve la lista de misiones.
async function refreshMissionStatus() {
    let running = [];
    try {
        const response = await fetch('/api/status');
        if (response.ok) running = (await response.json()).running || [];
    } catch (err) {
        console.error('Error consultando el estado de la misión:', err);
    }
    elMissionRunningBar.classList.toggle('hidden', running.length === 0);
    elMissionRunningId.textContent = running.join(', ');
    clearTimeout(statusTimer);
    if (running.length) {
        statusTimer = setTimeout(refreshMissionStatus, 3000);
    } else {
        elBtnStopMission.disabled = false;
        elBtnStopMission.innerHTML = '<i class="fa-solid fa-stop"></i> Detener';
    }
    return running;
}

async function stopMission() {
    elBtnStopMission.disabled = true;
    elBtnStopMission.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Aterrizando';
    try {
        const response = await fetch('/api/stop', { method: 'POST' });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || 'Error al detener la misión.');
        showToast(data.message, 'warning');
    } catch (err) {
        console.error(err);
        showToast(err.message, 'error');
        elBtnStopMission.disabled = false;
        elBtnStopMission.innerHTML = '<i class="fa-solid fa-stop"></i> Detener';
    }
    refreshMissionStatus();
}

const STEP_ICONS = {
    pending: 'fa-regular fa-circle',
    active: 'fa-solid fa-spinner fa-spin',
    done: 'fa-solid fa-circle-check',
    skipped: 'fa-solid fa-circle-minus',
    failed: 'fa-solid fa-circle-xmark'
};

async function loadRoutePlanConfig() {
    try {
        const response = await fetch('/api/route-plan/config');
        if (!response.ok) return;
        const cfg = await response.json();
        elChkRoutePlan.checked = !!cfg.enabled_default;
        if (cfg.model) {
            elChkRoutePlan.parentElement.title += ` Modelo: ${cfg.model}.`;
        }
    } catch (err) {
        console.error('Error leyendo la configuración del plan de ruta:', err);
    }
}

function setStep(step, state) {
    const li = document.querySelector(`#launch-steps li[data-step="${step}"]`);
    if (!li) return;
    li.className = state === 'pending' ? '' : state;
    li.querySelector('i').className = STEP_ICONS[state];
}

function setLaunchStatus(msg, isError = false) {
    elLaunchStatus.textContent = msg;
    elLaunchStatus.classList.toggle('error', isError);
}

function setLaunchProgress(fraction) {
    elLaunchProgressFill.style.width = `${Math.round(Math.max(0, Math.min(1, fraction)) * 100)}%`;
}

function logLine(msg) {
    elLaunchLog.textContent += msg + '\n';
    elLaunchLog.scrollTop = elLaunchLog.scrollHeight;
}

function openLaunchProgress() {
    elLaunchProgressTitle.textContent = `Preparando misión ${activeManifest.mission_id}`;
    ['plan', 'map', 'launch'].forEach(s => setStep(s, 'pending'));
    elLaunchLog.textContent = '';
    setLaunchProgress(0);
    setLaunchStatus('Iniciando...');
    elBtnCloseLaunchProgress.disabled = true;
    elModalLaunchProgress.classList.remove('hidden');
}

function finishLaunchProgress(msg, isError) {
    setLaunchStatus(msg, isError);
    if (!isError) setLaunchProgress(1);
    elBtnCloseLaunchProgress.disabled = false;
}

// Pide el plan a /api/route-plan y procesa el progreso (NDJSON). Devuelve true si
// el manifiesto quedó actualizado con el plan.
async function runRoutePlan() {
    setLaunchStatus('Solicitando el plan de ruta...');
    const response = await fetch('/api/route-plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ manifest: activeManifest })
    });
    if (!response.ok) {
        let detail = 'Error al pedir el plan de ruta.';
        try { detail = (await response.json()).detail || detail; } catch (e) { /* sin cuerpo JSON */ }
        setStep('plan', 'failed');
        setLaunchStatus(detail, true);
        logLine(detail);
        return false;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let ok = false;
    let failed = false;

    const handle = (ev) => {
        if (ev.type === 'status') {
            setLaunchStatus(ev.msg);
            logLine(ev.msg);
        } else if (ev.type === 'log') {
            logLine(ev.msg.replace(/^\[route_plan\]\s*/, ''));
        } else if (ev.type === 'progress') {
            const frac = ev.legs_total ? ev.legs_done / ev.legs_total : 0;
            setLaunchProgress(frac * 0.9);
            setLaunchStatus(`Analizando el mapa: tramo ${Math.min(ev.legs_done + 1, ev.legs_total)} de ${ev.legs_total} · ` +
                `${ev.queries} consulta(s) al VLM` + (ev.errors ? ` · ${ev.errors} con error` : ''));
        } else if (ev.type === 'error') {
            failed = true;
            setStep('plan', 'failed');
            setLaunchStatus(ev.msg, true);
            logLine(ev.msg);
        } else if (ev.type === 'result') {
            applyRoutePlanResult(ev);
            ok = true;
        }
    };

    while (true) {
        const { value, done } = await reader.read();
        if (value) buffer += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buffer.indexOf('\n')) >= 0) {
            const line = buffer.slice(0, nl).trim();
            buffer = buffer.slice(nl + 1);
            if (line) handle(JSON.parse(line));
        }
        if (done) break;
    }
    if (buffer.trim()) handle(JSON.parse(buffer));

    if (!ok && !failed) {
        setStep('plan', 'failed');
        setLaunchStatus('El plan de ruta terminó sin resultado.', true);
    }
    return ok && !failed;
}

function applyRoutePlanResult(ev) {
    setStep('plan', 'done');
    setStep('map', 'active');
    activeManifest = ev.manifest;
    syncManifestToEditor();

    const s = ev.summary || {};
    if (!ev.cached) {
        (ev.legs || []).forEach(l => {
            const desc = l.chosen === 'directo' ? 'recta' : `${l.chosen} (+${l.vias} punto(s) de paso)`;
            logLine(`  ${l.from} -> ${l.to}: ${desc}`);
        });
    }
    const resumen = `Plan de ruta listo${ev.cached ? ' (reutilizado)' : ''}: ` +
        `${s.legs_rerouted ?? 0} tramo(s) desviado(s), ${s.vias ?? 0} punto(s) de paso` +
        (ev.elapsed_s != null ? ` en ${ev.elapsed_s} s` : '') + '. Mapa actualizado.';
    logLine(resumen);
    setLaunchStatus(resumen);
    setLaunchProgress(0.9);
    showToast(resumen, 'success');
}

