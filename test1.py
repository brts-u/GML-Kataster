import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
try:
    import fiona
    import geopandas as gpd
    from lxml import etree

    FIONA_AVAILABLE = True
except ImportError:
    FIONA_AVAILABLE = False

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QComboBox, QListWidget,
                             QTextEdit, QLabel, QFileDialog, QMessageBox,
                             QSplitter, QTabWidget, QCheckBox)
from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import QPainter, QPen, QBrush, QColor, QPolygonF


class MapWidget(QWidget):
    """Widget do wyświetlania warstw GML na mapie z możliwością nawigacji"""

    def __init__(self):
        super().__init__()
        self.features = []
        self.bounds = None
        self.colors = [
            QColor(255, 0, 0, 150),
            QColor(0, 255, 0, 150),
            QColor(0, 0, 255, 150),
            QColor(255, 165, 0, 150),
            QColor(255, 0, 255, 150),
            QColor(0, 255, 255, 150),
            QColor(255, 255, 0, 150),
        ]
        self.scale = 1.0
        self.offset_x = 0
        self.offset_y = 0
        self.last_mouse_pos = None
        self.dragging = False
        self.mouse_world_coords = None

        self.setMinimumSize(400, 400)
        self.setMouseTracking(True)

        # Opcje wyświetlania
        self.show_labels = True
        self.show_points = True

    def set_features(self, features):
        """Ustawia obiekty do wyświetlenia"""
        self.features = features
        self.calculate_bounds()
        self.reset_view()
        self.update()

    def calculate_bounds(self):
        """Oblicza granice dla wszystkich obiektów"""
        if not self.features:
            self.bounds = None
            return

        min_x = min_y = float('inf')
        max_x = max_y = float('-inf')

        for feature in self.features:
            coords = self.extract_coordinates(feature)
            if coords:
                for x, y in coords:
                    min_x = min(min_x, x)
                    max_x = max(max_x, x)
                    min_y = min(min_y, y)
                    max_y = max(max_y, y)

        if min_x != float('inf'):
            # Dodaj margines
            width = max_x - min_x
            height = max_y - min_y

            # Jeśli width lub height = 0 (pojedynczy punkt), ustaw minimalny margines
            if width == 0:
                width = 100
            if height == 0:
                height = 100

            margin = max(width, height) * 0.1
            self.bounds = (min_x - margin, min_y - margin,
                           max_x + margin, max_y + margin)
            print(f"Calculated bounds: {self.bounds}")
        else:
            self.bounds = None
            print("No valid coordinates found for bounds calculation")

    def reset_view(self):
        """Resetuje widok do domyślnego"""
        if not self.bounds:
            return

        min_x, min_y, max_x, max_y = self.bounds
        width = max_x - min_x
        height = max_y - min_y

        if width == 0 or height == 0:
            return

        margin = 50
        scale_x = (self.width() - 2 * margin) / width
        scale_y = (self.height() - 2 * margin) / height
        self.scale = min(scale_x, scale_y)

        self.offset_x = 0
        self.offset_y = 0
        self.update()

    def extract_coordinates(self, feature):
        """Wydobywa współrzędne z obiektu GML lub GeoDataFrame"""
        coords = []

        # Jeśli feature ma atrybut geometry (z geopandas)
        if 'geometry' in feature and feature['geometry'] is not None:
            try:
                geom = feature['geometry']

                # Obsługa różnych typów geometrii
                if geom.geom_type == 'Point':
                    coords = [(geom.x, geom.y)]
                elif geom.geom_type == 'LineString':
                    coords = list(geom.coords)
                elif geom.geom_type == 'Polygon':
                    coords = list(geom.exterior.coords)
                elif geom.geom_type == 'MultiPoint':
                    coords = [point.coords[0] for point in geom.geoms]
                elif geom.geom_type == 'MultiLineString':
                    # Połącz wszystkie linie
                    for line in geom.geoms:
                        coords.extend(list(line.coords))
                elif geom.geom_type == 'MultiPolygon':
                    # Połącz wszystkie poligony
                    for poly in geom.geoms:
                        coords.extend(list(poly.exterior.coords))

                if coords:
                    return coords
            except Exception as e:
                print(f"Error extracting geometry: {e}")

        # Jeśli feature jest GeoSeries (bezpośredni obiekt z geopandas)
        if hasattr(feature, 'geometry') and feature.geometry is not None:
            try:
                geom = feature.geometry

                if geom.geom_type == 'Point':
                    return [(geom.x, geom.y)]
                elif geom.geom_type == 'LineString':
                    return list(geom.coords)
                elif geom.geom_type == 'Polygon':
                    return list(geom.exterior.coords)
                elif geom.geom_type == 'MultiPoint':
                    return [point.coords[0] for point in geom.geoms]
                elif geom.geom_type == 'MultiLineString':
                    coords = []
                    for line in geom.geoms:
                        coords.extend(list(line.coords))
                    return coords
                elif geom.geom_type == 'MultiPolygon':
                    coords = []
                    for poly in geom.geoms:
                        coords.extend(list(poly.exterior.coords))
                    return coords
            except Exception as e:
                print(f"Error extracting from GeoSeries: {e}")

        # Fallback do starego parsera dla dict
        def parse_pos_list(text):
            """Parsuje posList z GML"""
            try:
                numbers = list(map(float, text.split()))
                return [(numbers[i], numbers[i + 1]) for i in range(0, len(numbers), 2)]
            except:
                return []

        def parse_coordinates(text):
            """Parsuje różne formaty współrzędnych"""
            try:
                text = ' '.join(text.split())

                if ',' in text:
                    pairs = text.replace(',', ' ').split()
                    numbers = list(map(float, pairs))
                    return [(numbers[i], numbers[i + 1]) for i in range(0, len(numbers), 2)]
                else:
                    numbers = list(map(float, text.split()))
                    return [(numbers[i], numbers[i + 1]) for i in range(0, len(numbers), 2)]
            except:
                return []

        def search_coords(obj):
            """Rekurencyjnie szuka współrzędnych"""
            if isinstance(obj, dict):
                for key, value in obj.items():
                    key_lower = key.lower()
                    if 'poslist' in key_lower or 'pos' in key_lower:
                        if isinstance(value, str):
                            result = parse_pos_list(value)
                            if result:
                                return result
                    elif 'coordinates' in key_lower or 'coord' in key_lower:
                        if isinstance(value, str):
                            result = parse_coordinates(value)
                            if result:
                                return result
                    elif isinstance(value, (dict, list)):
                        result = search_coords(value)
                        if result:
                            return result
            elif isinstance(obj, list):
                for item in obj:
                    result = search_coords(item)
                    if result:
                        return result
            return None

        coords = search_coords(feature)
        return coords if coords else []

    def world_to_screen(self, x, y):
        """Konwertuje współrzędne światowe na ekranowe"""
        if not self.bounds:
            return QPointF(0, 0)

        min_x, min_y, max_x, max_y = self.bounds

        screen_x = (x - min_x) * self.scale + self.offset_x + self.width() / 2
        screen_y = self.height() / 2 - (y - min_y) * self.scale + self.offset_y

        return QPointF(screen_x, screen_y)

    def screen_to_world(self, screen_x, screen_y):
        """Konwertuje współrzędne ekranowe na światowe"""
        if not self.bounds:
            return None

        min_x, min_y, max_x, max_y = self.bounds

        world_x = (screen_x - self.width() / 2 - self.offset_x) / self.scale + min_x
        world_y = (self.height() / 2 - screen_y + self.offset_y) / self.scale + min_y

        return (world_x, world_y)

    def paintEvent(self, event):
        """Rysuje obiekty na mapie"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Tło
        painter.fillRect(self.rect(), QColor(245, 245, 245))

        # Rysuj siatkę
        self.draw_grid(painter)

        if not self.features or not self.bounds:
            painter.setPen(Qt.black)
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "Brak danych do wyświetlenia\n\nWczytaj plik GML i wybierz warstwę")
            return

        # Rysuj obiekty
        for idx, feature in enumerate(self.features):
            coords = self.extract_coordinates(feature)
            if not coords:
                continue

            color = self.colors[idx % len(self.colors)]

            # Przekształć współrzędne
            points = [self.world_to_screen(x, y) for x, y in coords]

            if len(points) < 1:
                continue

            # Określ typ geometrii
            is_closed = len(points) >= 3 and \
                        abs(points[0].x() - points[-1].x()) < 1 and \
                        abs(points[0].y() - points[-1].y()) < 1

            if is_closed:
                # Polygon
                polygon = QPolygonF(points)
                painter.setPen(QPen(color.darker(150), 2))
                painter.setBrush(QBrush(color))
                painter.drawPolygon(polygon)

                if self.show_labels:
                    # Oblicz centroid
                    center_x = sum(p.x() for p in points) / len(points)
                    center_y = sum(p.y() for p in points) / len(points)
                    painter.setPen(Qt.black)
                    painter.drawText(QPointF(center_x, center_y), f"#{idx + 1}")

            elif len(points) > 1:
                # LineString
                painter.setPen(QPen(color.darker(150), 3))
                for i in range(len(points) - 1):
                    painter.drawLine(points[i], points[i + 1])

                if self.show_points:
                    # Rysuj punkty
                    painter.setBrush(QBrush(color.darker(150)))
                    for point in points:
                        painter.drawEllipse(point, 4, 4)

                if self.show_labels:
                    mid_idx = len(points) // 2
                    painter.setPen(Qt.black)
                    painter.drawText(points[mid_idx], f"#{idx + 1}")
            else:
                # Point
                painter.setBrush(QBrush(color.darker(150)))
                painter.setPen(QPen(Qt.black, 2))
                painter.drawEllipse(points[0], 6, 6)

                if self.show_labels:
                    painter.drawText(points[0] + QPointF(10, 0), f"#{idx + 1}")

        # Rysuj informacje
        self.draw_info(painter)

    def draw_grid(self, painter):
        """Rysuje siatkę w tle"""
        painter.setPen(QPen(QColor(220, 220, 220), 1))

        # Linie pionowe
        for x in range(0, self.width(), 50):
            painter.drawLine(x, 0, x, self.height())

        # Linie poziome
        for y in range(0, self.height(), 50):
            painter.drawLine(0, y, self.width(), y)

    def draw_info(self, painter):
        """Rysuje informacje o widoku"""
        if not self.bounds:
            return

        min_x, min_y, max_x, max_y = self.bounds

        info_lines = [
            f"Granice: X: [{min_x:.2f}, {max_x:.2f}]",
            f"         Y: [{min_y:.2f}, {max_y:.2f}]",
            f"Skala: {self.scale:.4f}",
            f"Obiektów: {len(self.features)}"
        ]

        # Dodaj współrzędne kursora jeśli dostępne
        if self.mouse_world_coords:
            wx, wy = self.mouse_world_coords
            info_lines.append(f"Kursor: X: {wx:.2f}, Y: {wy:.2f}")

        painter.setPen(Qt.black)
        painter.setBrush(QBrush(QColor(255, 255, 255, 220)))

        # Oblicz rozmiar tła
        max_width = max(painter.fontMetrics().width(line) for line in info_lines)
        line_height = painter.fontMetrics().height()
        rect_height = len(info_lines) * line_height + 20

        rect = QRectF(10, 10, max_width + 20, rect_height)
        painter.drawRect(rect)

        # Rysuj tekst
        y = 20 + line_height
        for line in info_lines:
            painter.drawText(20, y, line)
            y += line_height

        # Instrukcje
        instructions = [
            "Nawigacja:",
            "• Przeciągnij myszką - przesuń widok",
            "• Kółko myszy - zmień skalę",
            "• R - resetuj widok"
        ]

        y_start = self.height() - len(instructions) * line_height - 30
        rect2 = QRectF(10, y_start, max_width + 20, len(instructions) * line_height + 20)
        painter.drawRect(rect2)

        y = y_start + line_height
        for line in instructions:
            painter.drawText(20, y, line)
            y += line_height

    def mousePressEvent(self, event):
        """Rozpoczyna przeciąganie"""
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.last_mouse_pos = event.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        """Przesuwa widok i aktualizuje współrzędne kursora"""
        # Aktualizuj współrzędne kursora
        coords = self.screen_to_world(event.pos().x(), event.pos().y())
        if coords:
            self.mouse_world_coords = coords

        if self.dragging and self.last_mouse_pos:
            delta = event.pos() - self.last_mouse_pos
            self.offset_x += delta.x()
            self.offset_y += delta.y()
            self.last_mouse_pos = event.pos()

        self.update()

    def mouseReleaseEvent(self, event):
        """Kończy przeciąganie"""
        if event.button() == Qt.LeftButton:
            self.dragging = False
            self.setCursor(Qt.ArrowCursor)

    def wheelEvent(self, event):
        """Zmienia skalę względem środka widoku"""
        # Qt5 używa delta() zamiast angleDelta()
        delta = event.angleDelta().y()

        # Oblicz współrzędne środka widoku przed skalowaniem
        center_x = self.width() / 2
        center_y = self.height() / 2
        world_center = self.screen_to_world(center_x, center_y)

        if not world_center:
            return

        # Zmień skalę
        old_scale = self.scale
        zoom_factor = 1.15 if delta > 0 else 1.0 / 1.15
        self.scale *= zoom_factor

        # Przelicz przesunięcie, aby środek widoku pozostał w tym samym miejscu
        # Nowe współrzędne ekranowe dla tego samego punktu światowego
        new_screen_pos = self.world_to_screen(world_center[0], world_center[1])

        # Skoryguj offset, aby punkt pozostał w środku
        self.offset_x += center_x - new_screen_pos.x()
        self.offset_y += center_y - new_screen_pos.y()

        self.update()

    def keyPressEvent(self, event):
        """Obsługuje skróty klawiszowe"""
        if event.key() == Qt.Key_R:
            self.reset_view()
        elif event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.scale *= 1.1
            self.update()
        elif event.key() == Qt.Key_Minus:
            self.scale *= 0.9
            self.update()


class GMLViewer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.gml_data = {}
        self.namespaces = {}

        self.setWindowTitle("Przeglądarka plików GML")
        self.setGeometry(100, 100, 1400, 900)

        self.init_ui()

    def init_ui(self):
        """Inicjalizuje interfejs użytkownika"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        # Górny panel z przyciskami
        top_layout = QHBoxLayout()

        load_btn = QPushButton("Wczytaj plik GML")
        load_btn.clicked.connect(self.load_gml)
        top_layout.addWidget(load_btn)

        top_layout.addWidget(QLabel("Wybierz warstwę:"))

        self.layer_combo = QComboBox()
        self.layer_combo.setMinimumWidth(500)
        self.layer_combo.currentTextChanged.connect(self.on_layer_select)
        top_layout.addWidget(self.layer_combo)

        top_layout.addStretch()

        main_layout.addLayout(top_layout)

        # Zakładki
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        # Zakładka 1: Lista obiektów
        self.create_list_tab()

        # Zakładka 2: Mapa
        self.create_map_tab()

        # Dolny panel informacyjny
        self.info_label = QLabel("Wczytaj plik GML aby rozpocząć")
        self.info_label.setStyleSheet("color: gray; padding: 5px;")
        main_layout.addWidget(self.info_label)

    def create_list_tab(self):
        """Tworzy zakładkę z listą obiektów"""
        tab = QWidget()
        layout = QHBoxLayout(tab)

        splitter = QSplitter(Qt.Horizontal)

        # Lewa strona - lista obiektów
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        left_layout.addWidget(QLabel("<b>Obiekty w warstwie:</b>"))

        self.objects_list = QListWidget()
        self.objects_list.currentRowChanged.connect(self.on_object_select)
        left_layout.addWidget(self.objects_list)

        splitter.addWidget(left_widget)

        # Prawa strona - szczegóły
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)

        right_layout.addWidget(QLabel("<b>Szczegóły obiektu:</b>"))

        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        self.details_text.setFontFamily("Courier")
        self.details_text.setFontPointSize(9)
        right_layout.addWidget(self.details_text)

        splitter.addWidget(right_widget)

        splitter.setSizes([400, 900])

        layout.addWidget(splitter)

        self.tabs.addTab(tab, "📋 Lista obiektów")

    def create_map_tab(self):
        """Tworzy zakładkę z mapą"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # Panel kontrolek
        controls_layout = QHBoxLayout()

        reset_btn = QPushButton("Resetuj widok (R)")
        reset_btn.clicked.connect(self.reset_map_view)
        controls_layout.addWidget(reset_btn)

        zoom_in_btn = QPushButton("Przybliż (+)")
        zoom_in_btn.clicked.connect(self.zoom_in)
        controls_layout.addWidget(zoom_in_btn)

        zoom_out_btn = QPushButton("Oddal (-)")
        zoom_out_btn.clicked.connect(self.zoom_out)
        controls_layout.addWidget(zoom_out_btn)

        controls_layout.addStretch()

        self.show_labels_cb = QCheckBox("Pokaż etykiety")
        self.show_labels_cb.setChecked(True)
        self.show_labels_cb.stateChanged.connect(self.toggle_labels)
        controls_layout.addWidget(self.show_labels_cb)

        self.show_points_cb = QCheckBox("Pokaż punkty")
        self.show_points_cb.setChecked(True)
        self.show_points_cb.stateChanged.connect(self.toggle_points)
        controls_layout.addWidget(self.show_points_cb)

        layout.addLayout(controls_layout)

        # Mapa
        self.map_widget = MapWidget()
        self.map_widget.setFocusPolicy(Qt.StrongFocus)
        layout.addWidget(self.map_widget)

        self.tabs.addTab(tab, "🗺️ Mapa")

    def reset_map_view(self):
        """Resetuje widok mapy"""
        self.map_widget.reset_view()

    def zoom_in(self):
        """Przybliża mapę"""
        self.map_widget.scale *= 1.2
        self.map_widget.update()

    def zoom_out(self):
        """Oddala mapę"""
        self.map_widget.scale *= 0.8
        self.map_widget.update()

    def toggle_labels(self, state):
        """Przełącza wyświetlanie etykiet"""
        self.map_widget.show_labels = (state == Qt.Checked)
        self.map_widget.update()

    def toggle_points(self, state):
        """Przełącza wyświetlanie punktów"""
        self.map_widget.show_points = (state == Qt.Checked)
        self.map_widget.update()

    def load_gml(self):
        """Wczytuje plik GML"""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Wybierz plik GML",
            "",
            "Pliki GML (*.gml *.xml);;Wszystkie pliki (*.*)"
        )

        if not filename:
            return

        try:
            if FIONA_AVAILABLE:
                self.load_gml_with_fiona(filename)
            else:
                self.load_gml_with_etree(filename)

        except Exception as e:
            QMessageBox.critical(self, "Błąd", f"Nie można wczytać pliku:\n{str(e)}")
            self.info_label.setText(f"✗ Błąd wczytywania: {str(e)}")
            self.info_label.setStyleSheet("color: red; padding: 5px;")

    def load_gml_with_fiona(self, filename):
        """Wczytuje plik GML używając fiona i geopandas"""
        self.gml_data = {}

        with fiona.Env():
            layers = fiona.listlayers(filename)

            for layer in layers:
                try:
                    gdf = gpd.read_file(filename, layer=layer)

                    # Konwertuj GeoDataFrame do listy obiektów
                    features = []
                    for idx, row in gdf.iterrows():
                        feature = {
                            '_gdf_row': row,
                            'geometry': row.geometry,
                            '_element_name': layer
                        }

                        # Dodaj wszystkie atrybuty
                        for col in gdf.columns:
                            if col != 'geometry':
                                feature[col] = row[col]

                        features.append(feature)

                    self.gml_data[layer] = features
                    print(f"Layer: {layer}, Number of features: {len(features)}")

                except Exception as e:
                    print(f"Błąd wczytywania warstwy {layer}: {e}")

        # Aktualizuj interfejs
        layers = list(self.gml_data.keys())
        self.layer_combo.clear()
        self.layer_combo.addItems(layers)

        if layers:
            self.on_layer_select(layers[0])

        self.info_label.setText(f"✓ Wczytano plik: {filename} | Warstw: {len(layers)}")
        self.info_label.setStyleSheet("color: green; padding: 5px;")

    def load_gml_with_etree(self, filename):
        """Wczytuje plik GML używając ElementTree (fallback)"""
        tree = ET.parse(filename)
        root = tree.getroot()

        # Pobierz przestrzenie nazw
        try:
            self.namespaces = dict([node for _, node in
                                    ET.iterparse(filename, events=['start-ns'])])
        except:
            self.namespaces = {}

        # Parsuj dane
        self.parse_gml(root)

        # Aktualizuj interfejs
        layers = list(self.gml_data.keys())
        self.layer_combo.clear()
        self.layer_combo.addItems(layers)

        if layers:
            self.on_layer_select(layers[0])

        self.info_label.setText(
            f"✓ Wczytano plik: {filename} | Warstw: {len(layers)} (ElementTree - zainstaluj fiona i geopandas dla pełnej obsługi)")
        self.info_label.setStyleSheet("color: orange; padding: 5px;")

    def parse_gml(self, root):
        """Parsuje plik GML"""
        self.gml_data = defaultdict(list)

        for child in root.iter():
            tag = self.clean_tag(child.tag)

            if tag in ['FeatureCollection', 'featureCollection', 'boundedBy']:
                continue

            if 'member' in tag.lower() or 'feature' in tag.lower():
                for feature in child:
                    feature_tag = self.clean_tag(feature.tag)
                    layer_name = feature_tag

                    feature_data = self.extract_feature_data(feature)
                    feature_data['_element_name'] = feature_tag

                    self.gml_data[layer_name].append(feature_data)

        if not self.gml_data:
            self.parse_alternative_structure(root)

    def parse_alternative_structure(self, root):
        """Alternatywne parsowanie"""
        for child in root:
            tag = self.clean_tag(child.tag)
            if tag not in ['boundedBy', 'name', 'description']:
                feature_data = self.extract_feature_data(child)
                feature_data['_element_name'] = tag
                self.gml_data[tag].append(feature_data)

    def extract_feature_data(self, element):
        """Wydobywa dane z elementu"""
        data = {}

        if element.attrib:
            data['_attributes'] = dict(element.attrib)

        if element.text and element.text.strip():
            data['_text'] = element.text.strip()

        for child in element:
            tag = self.clean_tag(child.tag)
            child_data = self.extract_feature_data(child)

            if len(child_data) == 1 and '_text' in child_data:
                data[tag] = child_data['_text']
            elif child_data:
                data[tag] = child_data
            elif child.text and child.text.strip():
                data[tag] = child.text.strip()

        return data

    def clean_tag(self, tag):
        """Usuwa przestrzeń nazw z tagu"""
        if '}' in tag:
            return tag.split('}')[1]
        return tag

    def on_layer_select(self, layer_name):
        """Obsługuje wybór warstwy"""
        if not layer_name or layer_name not in self.gml_data:
            return

        objects = self.gml_data[layer_name]

        # Aktualizuj listę obiektów
        self.objects_list.clear()
        for i, obj in enumerate(objects, 1):
            obj_id = obj.get('_attributes', {}).get('id',
                                                    obj.get('_attributes', {}).get('gml:id',
                                                                                   obj.get('id', f'Obiekt {i}')))
            self.objects_list.addItem(f"{i}. {obj_id}")

        # Debug: sprawdź pierwszy obiekt
        if objects:
            print(f"First object keys: {objects[0].keys()}")
            if 'geometry' in objects[0]:
                print(f"Geometry type: {objects[0]['geometry'].geom_type if objects[0]['geometry'] else 'None'}")
                if objects[0]['geometry']:
                    print(f"Geometry bounds: {objects[0]['geometry'].bounds}")

        # Aktualizuj mapę
        self.map_widget.set_features(objects)

        self.info_label.setText(f"Warstwa: {layer_name} | Obiektów: {len(objects)}")
        self.info_label.setStyleSheet("color: blue; padding: 5px;")

    def on_object_select(self, index):
        """Obsługuje wybór obiektu"""
        if index < 0:
            return

        layer_name = self.layer_combo.currentText()
        if not layer_name:
            return

        obj = self.gml_data[layer_name][index]

        self.details_text.clear()

        # Jeśli obiekt pochodzi z GeoDataFrame
        if '_gdf_row' in obj:
            self.display_gdf_object(obj)
        else:
            self.display_object_details(obj)

    def display_gdf_object(self, obj):
        """Wyświetla szczegóły obiektu z GeoDataFrame"""
        self.details_text.append("<h3>Atrybuty obiektu:</h3>")

        for key, value in obj.items():
            if key in ['_gdf_row', 'geometry', '_element_name']:
                continue

            # Formatuj wartość
            if hasattr(value, '__len__') and not isinstance(value, str):
                value_str = f"[{len(value)} elementów]"
            else:
                value_str = str(value)

            self.details_text.append(f"<b>{key}:</b> {value_str}")

        # Informacje o geometrii
        if 'geometry' in obj and obj['geometry'] is not None:
            geom = obj['geometry']
            self.details_text.append("<br><h3>Geometria:</h3>")
            self.details_text.append(f"<b>Typ:</b> {geom.geom_type}")
            self.details_text.append(f"<b>Granice:</b> {geom.bounds}")

            if geom.geom_type == 'Point':
                self.details_text.append(f"<b>Współrzędne:</b> X: {geom.x:.6f}, Y: {geom.y:.6f}")
            elif geom.geom_type in ['LineString', 'Polygon']:
                coords = list(geom.exterior.coords) if geom.geom_type == 'Polygon' else list(geom.coords)
                self.details_text.append(f"<b>Liczba punktów:</b> {len(coords)}")
                self.details_text.append("<b>Pierwsze współrzędne:</b>")
                for i, (x, y) in enumerate(coords[:5]):
                    self.details_text.append(f"  {i + 1}. X: {x:.6f}, Y: {y:.6f}")
                if len(coords) > 5:
                    self.details_text.append(f"  ... (jeszcze {len(coords) - 5} punktów)")
            elif geom.geom_type.startswith('Multi'):
                self.details_text.append(f"<b>Liczba geometrii:</b> {len(geom.geoms)}")

            self.details_text.append(f"<b>Pole powierzchni:</b> {geom.area:.2f}")
            self.details_text.append(f"<b>Długość:</b> {geom.length:.2f}")

    def display_object_details(self, obj, indent=0):
        """Wyświetla szczegóły obiektu"""
        indent_str = "  " * indent

        for key, value in obj.items():
            if key.startswith('_'):
                continue

            if isinstance(value, dict):
                self.details_text.append(f"{indent_str}<b>{key}:</b>")
                self.display_object_details(value, indent + 1)
            elif isinstance(value, list):
                self.details_text.append(f"{indent_str}<b>{key}:</b> [{len(value)} elementów]")
                for item in value:
                    if isinstance(item, dict):
                        self.display_object_details(item, indent + 1)
                    else:
                        self.details_text.append(f"{indent_str}  - {item}")
            else:
                self.details_text.append(f"{indent_str}<b>{key}:</b> {value}")

        if '_attributes' in obj:
            self.details_text.append(f"{indent_str}<i>[Atrybuty]:</i>")
            for attr, val in obj['_attributes'].items():
                self.details_text.append(f"{indent_str}  <span style='color: green;'>@{attr}:</span> {val}")


def main():
    app = QApplication(sys.argv)

    # Sprawdź dostępność bibliotek
    if not FIONA_AVAILABLE:
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Brakujące biblioteki")
        msg.setText("Biblioteki fiona i geopandas nie są zainstalowane.")
        msg.setInformativeText("Aplikacja będzie działać z ograniczoną funkcjonalnością.\n\n"
                               "Aby zainstalować wymagane biblioteki, uruchom:\n"
                               "pip install fiona geopandas\n\n"
                               "Czy chcesz kontynuować?")
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.setDefaultButton(QMessageBox.Yes)

        if msg.exec_() == QMessageBox.No:
            return

    window = GMLViewer()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()