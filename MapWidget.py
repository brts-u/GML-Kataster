import json
from PyQt5.QtGui import QPainter, QPen, QBrush, QColor, QPolygonF, QWheelEvent, QPainterPath
from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore import Qt, QPointF, QRectF

class MapWidget(QWidget):
    """Widget do wyświetlania warstw GML na mapie z możliwością nawigacji"""

    def __init__(self):
        super().__init__()
        self.layers_data = {}  # Słownik: nazwa_warstwy -> lista obiektów
        self.visible_layers = set()  # Zestaw widocznych warstw
        self.layer_styles = {}  # Słownik stylów dla warstw
        self.bounds = None
        self.default_colors = [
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

    def load_styles_from_json(self, json_path):
        """Wczytuje style warstw z pliku JSON"""
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                self.layer_styles = json.load(f)
            print(f"Loaded styles for {len(self.layer_styles)} layers")
            return True
        except Exception as e:
            print(f"Error loading styles: {e}")
            return False

    def get_layer_style(self, layer_name, default_index=0):
        """Zwraca styl dla warstwy (z JSON lub domyślny)"""
        if layer_name in self.layer_styles:
            style = self.layer_styles[layer_name]
            return {
                'fillColor': QColor(style.get('fillColor', '#FF0000')),
                'strokeColor': QColor(style.get('strokeColor', '#000000')),
                'strokeWidth': style.get('strokeWidth', 2)
            }
        else:
            # Domyślny styl
            color = self.default_colors[default_index % len(self.default_colors)]
            return {
                'fillColor': color,
                'strokeColor': color.darker(150),
                'strokeWidth': 2
            }

    def set_layers(self, layers_dict):
        """Ustawia wszystkie warstwy"""
        self.layers_data = layers_dict
        self.visible_layers = set(layers_dict.keys())  # Wszystkie widoczne na start
        self.calculate_bounds()
        self.reset_view()
        self.update()

    def set_layer_visible(self, layer_name, visible):
        """Ustawia widoczność warstwy"""
        if visible:
            self.visible_layers.add(layer_name)
        else:
            self.visible_layers.discard(layer_name)
        self.update()

    def is_layer_visible(self, layer_name):
        """Sprawdza czy warstwa jest widoczna"""
        return layer_name in self.visible_layers

    def set_features(self, features):
        """Ustawia obiekty do wyświetlenia (dla kompatybilności wstecznej)"""
        self.layers_data = {'default': features}
        self.visible_layers = {'default'}
        self.calculate_bounds()
        self.reset_view()
        self.update()

    def calculate_bounds(self):
        """Oblicza granice dla wszystkich widocznych warstw"""
        if not self.layers_data:
            self.bounds = None
            return

        min_x = min_y = float('inf')
        max_x = max_y = float('-inf')

        for layer_name, features in self.layers_data.items():
            if layer_name not in self.visible_layers:
                continue

            for feature in features:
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

        if not self.layers_data or not self.bounds:
            painter.setPen(Qt.black)
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "Brak danych do wyświetlenia\n\nWczytaj plik GML i wybierz warstwy")
            return

        # Rysuj wszystkie widoczne warstwy
        layer_index = 0
        for layer_name in sorted(self.layers_data.keys()):
            if layer_name not in self.visible_layers:
                continue

            features = self.layers_data[layer_name]
            style = self.get_layer_style(layer_name, layer_index)

            # Rysuj obiekty z tej warstwy
            for idx, feature in enumerate(features):
                coords = self.extract_coordinates(feature)
                if not coords:
                    continue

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
                    painter.setPen(QPen(style['strokeColor'], style['strokeWidth']))
                    painter.setBrush(QBrush(style['fillColor']))
                    painter.drawPolygon(polygon)

                elif len(points) > 1:
                    # LineString
                    painter.setPen(QPen(style['strokeColor'], style['strokeWidth']))
                    for i in range(len(points) - 1):
                        painter.drawLine(points[i], points[i + 1])

                    if self.show_points:
                        # Rysuj punkty
                        painter.setBrush(QBrush(style['strokeColor']))
                        for point in points:
                            painter.drawEllipse(point, 4, 4)
                else:
                    # Point
                    painter.setBrush(QBrush(style['strokeColor']))
                    painter.setPen(QPen(Qt.black, 2))
                    painter.drawEllipse(points[0], 6, 6)

            layer_index += 1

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

        total_features = sum(len(features) for layer_name, features in self.layers_data.items()
                             if layer_name in self.visible_layers)

        info_lines = [
            f"Granice: X: [{min_x:.2f}, {max_x:.2f}]",
            f"         Y: [{min_y:.2f}, {max_y:.2f}]",
            f"Skala: {self.scale:.4f}",
            f"Warstw: {len(self.visible_layers)}/{len(self.layers_data)}",
            f"Obiektów: {total_features}"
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