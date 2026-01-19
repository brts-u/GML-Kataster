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
                             QSplitter, QTabWidget, QCheckBox, QListWidgetItem)
from PyQt5.QtCore import Qt

from MapWidget import MapWidget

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
        main_layout = QHBoxLayout(tab)

        # Lewy panel - kontrolki i warstwy
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_panel.setMaximumWidth(300)

        # Panel kontrolek
        controls_group = QWidget()
        controls_layout = QVBoxLayout(controls_group)

        controls_layout.addWidget(QLabel("<b>Kontrolki:</b>"))

        reset_btn = QPushButton("Resetuj widok (R)")
        reset_btn.clicked.connect(self.reset_map_view)
        controls_layout.addWidget(reset_btn)

        zoom_layout = QHBoxLayout()
        zoom_in_btn = QPushButton("Przybliż (+)")
        zoom_in_btn.clicked.connect(self.zoom_in)
        zoom_layout.addWidget(zoom_in_btn)

        zoom_out_btn = QPushButton("Oddal (-)")
        zoom_out_btn.clicked.connect(self.zoom_out)
        zoom_layout.addWidget(zoom_out_btn)
        controls_layout.addLayout(zoom_layout)

        self.show_labels_cb = QCheckBox("Pokaż etykiety")
        self.show_labels_cb.setChecked(True)
        self.show_labels_cb.stateChanged.connect(self.toggle_labels)
        controls_layout.addWidget(self.show_labels_cb)

        self.show_points_cb = QCheckBox("Pokaż punkty")
        self.show_points_cb.setChecked(True)
        self.show_points_cb.stateChanged.connect(self.toggle_points)
        controls_layout.addWidget(self.show_points_cb)

        # Przycisk wczytania stylów
        load_styles_btn = QPushButton("Wczytaj style JSON")
        load_styles_btn.clicked.connect(self.load_styles_json)
        controls_layout.addWidget(load_styles_btn)

        left_layout.addWidget(controls_group)

        # Lista warstw z checkboxami
        left_layout.addWidget(QLabel("<b>Widoczne warstwy:</b>"))

        self.layers_list = QListWidget()
        self.layers_list.itemChanged.connect(self.on_layer_visibility_changed)
        left_layout.addWidget(self.layers_list)

        # Przyciski zaznaczania
        select_layout = QHBoxLayout()
        select_all_btn = QPushButton("Zaznacz wszystkie")
        select_all_btn.clicked.connect(self.select_all_layers)
        select_layout.addWidget(select_all_btn)

        deselect_all_btn = QPushButton("Odznacz wszystkie")
        deselect_all_btn.clicked.connect(self.deselect_all_layers)
        select_layout.addWidget(deselect_all_btn)
        left_layout.addLayout(select_layout)

        main_layout.addWidget(left_panel)

        # Mapa
        self.map_widget = MapWidget()
        self.map_widget.setFocusPolicy(Qt.StrongFocus)
        main_layout.addWidget(self.map_widget)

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

    def load_styles_json(self):
        """Wczytuje plik JSON ze stylami"""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Wybierz plik JSON ze stylami",
            "",
            "Pliki JSON (*.json);;Wszystkie pliki (*.*)"
        )

        if filename:
            if self.map_widget.load_styles_from_json(filename):
                QMessageBox.information(self, "Sukces",
                                        f"Wczytano style z pliku:\n{filename}")
                self.map_widget.update()
            else:
                QMessageBox.warning(self, "Błąd",
                                    "Nie można wczytać pliku ze stylami")

    def update_layers_list(self):
        """Aktualizuje listę warstw z checkboxami"""
        self.layers_list.clear()

        for layer_name in sorted(self.gml_data.keys()):
            item = QListWidgetItem(layer_name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.layers_list.addItem(item)

    def on_layer_visibility_changed(self, item):
        """Obsługuje zmianę widoczności warstwy"""
        layer_name = item.text()
        is_visible = item.checkState() == Qt.Checked
        self.map_widget.set_layer_visible(layer_name, is_visible)

        # Przelicz granice i zaktualizuj widok
        self.map_widget.calculate_bounds()
        self.map_widget.update()

    def select_all_layers(self):
        """Zaznacza wszystkie warstwy"""
        for i in range(self.layers_list.count()):
            item = self.layers_list.item(i)
            item.setCheckState(Qt.Checked)

    def deselect_all_layers(self):
        """Odznacza wszystkie warstwy"""
        for i in range(self.layers_list.count()):
            item = self.layers_list.item(i)
            item.setCheckState(Qt.Unchecked)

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

        # Zaktualizuj mapę ze wszystkimi warstwami
        self.map_widget.set_layers(self.gml_data)
        self.update_layers_list()

        self.info_label.setText(
            f"Warstwa: {layer_name} | Obiektów: {len(objects)} | Wszystkich warstw: {len(self.gml_data)}")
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