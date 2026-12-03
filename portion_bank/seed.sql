-- Datos de AlimentaFit, Listas de Porciones, versión 1.6.
-- NULL identifica datos que la fuente no indica.

INSERT INTO catalog_source (id, title, version, filename, author, basis, sha256, page_count, serving_note) VALUES
    (1, 'Listas de Porciones', '1.6', 'Listas Porciones 1.6.pdf', 'Dr. Juan Pablo Soto Restrepo, MSc', 'AlimentaFit. Basado en datos del FoodData Central del USDA.', 'ca512362b53fdc9219afd6ac156f8e4623a7025127e6063be0386c5401baa1f5', 8, 'Cada valor equivale a 1 porción del grupo de alimentos.')
ON CONFLICT DO NOTHING;

INSERT INTO portion_group (id, name, kcal, carbs_g, protein_g, fat_g, note, source_page) VALUES
    ('fruta', 'Fruta', 60, 15, NULL, NULL, 'El carbohidrato se identifica como azúcar.', 8),
    ('vegetales', 'Vegetales', 25, 5, 2, NULL, NULL, 8),
    ('carbohidrato', 'Carbohidrato', 80, 15, 1, 2, 'El carbohidrato indicado no incluye fibra.', 8),
    ('proteina_magra', 'Proteína Magra', 45, NULL, 7, 2, NULL, 8),
    ('proteina_media', 'Proteína Media', 75, NULL, 7, 5, NULL, 8),
    ('grasa', 'Grasa', 45, NULL, NULL, 5, NULL, 8),
    ('frutos_secos', 'Frutos Secos', 180, 7, 5, 15, NULL, 8),
    ('lacteo', 'Lácteo', 100, 12, 8, 2, NULL, 8)
ON CONFLICT DO NOTHING;

INSERT INTO section (id, name, group_id, source_page, note) VALUES
    ('carbohidratos_cereales_y_harinas', 'Carbohidratos - Cereales y Harinas', 'carbohidrato', 2, NULL),
    ('carbohidratos_vegetales_harinosos', 'Carbohidrato - Vegetal Harinoso', 'carbohidrato', 2, NULL),
    ('carbohidratos_legumbres', 'Carbohidrato - Legumbre', 'carbohidrato', 2, NULL),
    ('frutas', 'Frutas', 'fruta', 3, NULL),
    ('vegetales', 'Vegetales', 'vegetales', 4, NULL),
    ('proteinas_magras', 'Proteínas Magras', 'proteina_magra', 5, NULL),
    ('proteinas_medias', 'Proteínas Medias', 'proteina_media', 5, NULL),
    ('lacteos', 'Lácteos', 'lacteo', 5, NULL),
    ('frutos_secos', 'Frutos Secos', 'frutos_secos', 5, NULL),
    ('grasas_saturadas', 'Grasas Saturadas', 'grasa', 6, NULL),
    ('grasas_monoinsaturadas', 'Grasas Monoinsaturadas', 'grasa', 6, NULL),
    ('grasas_poliinsaturadas', 'Grasas Poliinsaturadas', 'grasa', 6, NULL),
    ('alimentos_fiesteros', 'Alimentos Fiesteros', NULL, 7, NULL),
    ('alimentos_libres', 'Alimentos Libres', NULL, 7, 'Revisar etiqueta que mencione 0 kcal.')
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (1, 'carbohidratos_cereales_y_harinas', 'Arroz blanco', '1/3 taza', 20, 'g', 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (2, 'carbohidratos_cereales_y_harinas', 'Arroz integral', '1/3 taza', 20, 'g', 70, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (3, 'carbohidratos_cereales_y_harinas', 'Avena', '1/4 taza', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (4, 'carbohidratos_cereales_y_harinas', 'Canelones', '2 unidades', 20, 'g', 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (5, 'carbohidratos_cereales_y_harinas', 'Cereal desayuno azucarado', '1/2 taza', 17, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (6, 'carbohidratos_cereales_y_harinas', 'Cereal desayuno sin azúcar', '3/4 taza', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (7, 'carbohidratos_cereales_y_harinas', 'Galleta María, Soda o Saníssimo', '1 paquete', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (8, 'carbohidratos_cereales_y_harinas', 'Gallo Pinto', '1/3 taza', NULL, NULL, 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (9, 'carbohidratos_cereales_y_harinas', 'Granola', '1/4 taza', NULL, NULL, 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (10, 'carbohidratos_cereales_y_harinas', 'Harina de Maíz', '3 cucharadas', NULL, NULL, 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (11, 'carbohidratos_cereales_y_harinas', 'Harina de Trigo', '3 cucharadas', NULL, NULL, 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (12, 'carbohidratos_cereales_y_harinas', 'Tortilla de Maíz', '2 unidades', NULL, NULL, 35, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (13, 'carbohidratos_cereales_y_harinas', 'Tortilla de Trigo', '1 unidad', NULL, NULL, 35, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (14, 'carbohidratos_cereales_y_harinas', 'Leche de Almendras regular', '1.5 tazas', 350, 'ml', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (15, 'carbohidratos_cereales_y_harinas', 'Pan Blanco o Integral', '1 tajada', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (16, 'carbohidratos_cereales_y_harinas', 'Pan Pita', '1/2 unidad', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (17, 'carbohidratos_cereales_y_harinas', 'Pan Baguette', '5 cm', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (18, 'carbohidratos_cereales_y_harinas', 'Palomitas de Maíz', '2.5 tazas', NULL, NULL, 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (19, 'carbohidratos_cereales_y_harinas', 'Harina Pancake (preferir de agregar sólo agua)', '1/4 taza', 23, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (20, 'carbohidratos_cereales_y_harinas', 'Pasta Blanca o Integral', '1/2 taza', 20, 'g', 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (21, 'carbohidratos_cereales_y_harinas', 'Quinoa', '1/3 taza', 25, 'g', 70, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (22, 'carbohidratos_vegetales_harinosos', 'Ayote mantequilla', '1.5 tazas', 200, 'g', 185, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (23, 'carbohidratos_vegetales_harinosos', 'Camote (incluye en puré)', '1/2 taza', 115, 'g', 85, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (24, 'carbohidratos_vegetales_harinosos', 'Papa (incluye en puré)', '1/2 taza', 115, 'g', 85, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (25, 'carbohidratos_vegetales_harinosos', 'Plátano', '1/4 de unidad', 65, 'g', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (26, 'carbohidratos_vegetales_harinosos', 'Pejibaye', '1 y 1/2 unidad', 40, 'g', 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (27, 'carbohidratos_vegetales_harinosos', 'Yuca', '1/2 unidad', 50, 'g', 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (28, 'carbohidratos_legumbres', 'Frijoles', '1/3 taza sin caldo', 25, 'g', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (29, 'carbohidratos_legumbres', 'Falafel (mejor revisar etiqueta y buscar 80kcal)', '1 unidad', 25, 'g', 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (30, 'carbohidratos_legumbres', 'Lentejas', '1/3 taza sin caldo', 25, 'g', 75, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (31, 'carbohidratos_legumbres', 'Garbanzos', '1/3 taza sin caldo', 25, 'g', 55, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (32, 'carbohidratos_legumbres', 'Petit Pois o Alverjas', '1/3 taza sin caldo', 100, 'g', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (33, 'carbohidratos_legumbres', 'Hummus', '¼ de taza', 35, 'g', 35, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (34, 'carbohidratos_legumbres', 'Edamame', '2/3 de taza', 65, 'g', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (35, 'frutas', 'Agua de Pipa', '1 taza', 250, 'ml', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (36, 'frutas', 'Arándano', '3/4 taza', 150, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (37, 'frutas', 'Albaricoque', '1 unidad', 140, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (38, 'frutas', 'Azúcar, miel, jalea, sirope, tricopilia', '1 cda', 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (39, 'frutas', 'Banano sin cáscara', '1 unidad', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (40, 'frutas', 'Carambola', '2 unidades', 230, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (41, 'frutas', 'Cas', '1 taza', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (42, 'frutas', 'Ciruela', '2 unidades', 135, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (43, 'frutas', 'Ciruela pasa', '3 unidades', 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (44, 'frutas', 'Durazno', '1 unidad', 155, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (45, 'frutas', 'Dátiles', '3 unidades', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (46, 'frutas', 'Fresas', '1.25 taza', 200, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (47, 'frutas', 'Frambuesa', '1 taza', 125, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (48, 'frutas', 'Bebida hidratante en polvo (tipo gatorade)', '1 cda', 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (49, 'frutas', 'Bebida hidratante regular', '250ml', 250, 'ml', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (50, 'frutas', 'Guayaba', '1 unidad', 150, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (51, 'frutas', 'Granadilla', '2 unidades', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (52, 'frutas', 'Guanábana', '1/2 taza', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (53, 'frutas', 'Goji Berries', '3 cucharadas', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (54, 'frutas', 'Higos Naturales', '2 unidades peq.', 80, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (55, 'frutas', 'Mamón Chino', '10 unidades', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (56, 'frutas', 'Mandarina', '1 unidad grande', 120, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (57, 'frutas', 'Manga', '1/2 taza', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (58, 'frutas', 'Mango verde pequeño', '1 unidad', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (59, 'frutas', 'Manzana', '1 unidad', 110, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (60, 'frutas', 'Manzana de agua', '3 unidades peq.', 200, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (61, 'frutas', 'Maracuyá', '1 unidad', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (62, 'frutas', 'Melocotón', '1 unidad', 160, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (63, 'frutas', 'Melón', '1 taza', 185, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (64, 'frutas', 'Mermelada (Revisar etiqueta)', '1 cda', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (65, 'frutas', 'Mora', '1 taza', 160, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (66, 'frutas', 'Naranja', '1 unidad', 130, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (67, 'frutas', 'Pasas', '1/8 taza', 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (68, 'frutas', 'Papaya', '1 taza', 145, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (69, 'frutas', 'Pera Grande', '1 unidad', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (70, 'frutas', 'Piña', '1 tajada', 120, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (71, 'frutas', 'Sandía', '1.25 taza', 200, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (72, 'frutas', 'Uchuva', NULL, 125, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (73, 'frutas', 'Uvas', '7 unidades', 85, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (74, 'frutas', 'Kiwi', '1 unidad', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (75, 'frutas', 'Jocote', '5 unidades', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (76, 'frutas', 'Jugo de Fruta', '1/2 taza', 125, 'ml', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (77, 'frutas', 'Jugo Naranja Dos Pinos', NULL, 100, 'ml', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (78, 'frutas', 'Fruta Deshidratada', '1/4 de taza', 18, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (79, 'vegetales', 'Alcachofa', 'Libre', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (80, 'vegetales', 'Apio', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (81, 'vegetales', 'Acelga', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (82, 'vegetales', 'Arúgula', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (83, 'vegetales', 'Alfalfa o Frijol Nacido', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (84, 'vegetales', 'Berenjena', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (85, 'vegetales', 'Berros', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (86, 'vegetales', 'Brócoli', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (87, 'vegetales', 'Cebolla', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (88, 'vegetales', 'Cebollín', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (89, 'vegetales', 'Champiñones', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (90, 'vegetales', 'Chayote', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (91, 'vegetales', 'Chile Dulce', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (92, 'vegetales', 'Coliflor', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (93, 'vegetales', 'Col de Bruselas', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (94, 'vegetales', 'Culantro', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (95, 'vegetales', 'Espinaca', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (96, 'vegetales', 'Espárragos', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (97, 'vegetales', 'Hojas de Remolacha', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (98, 'vegetales', 'Hongos', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (99, 'vegetales', 'Lechuga', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (100, 'vegetales', 'Pepino', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (101, 'vegetales', 'Pepinillos (sin azúcar)', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (102, 'vegetales', 'Palmito', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (103, 'vegetales', 'Rábano', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (104, 'vegetales', 'Repollo', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (105, 'vegetales', 'Remolacha', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (106, 'vegetales', 'Tomate', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (107, 'vegetales', 'Vainicas', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (108, 'vegetales', 'Zanahoria', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (109, 'vegetales', 'Zapallo', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (110, 'vegetales', 'Zucchini', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (111, 'proteinas_magras', 'Atún en Agua', '2 cucharadas', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (112, 'proteinas_magras', 'Carne de Res Sin Grasa Visible', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (113, 'proteinas_magras', 'Camarones', '3 medianos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (114, 'proteinas_magras', 'Clara de Huevo', '2 unidades', 65, 'g', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (115, 'proteinas_magras', 'Jamón light', '2 rebanadas', 40, 'g', 40, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (116, 'proteinas_magras', 'Lomo de Cerdo', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (117, 'proteinas_magras', 'Muslo de Pollo Sin Piel', '1 unidad', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (118, 'proteinas_magras', 'Ostras', '6 medianas', 75, 'g', 100, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (119, 'proteinas_magras', 'Pechuga de Pollo', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (120, 'proteinas_magras', 'Pescados (salmón, trucha, tilapia, corvina)', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (121, 'proteinas_magras', 'Queso Cottage', '¼ taza', NULL, NULL, 55, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (122, 'proteinas_magras', 'Queso muy bajo en grasa', '1 cajita de fósforos', 30, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (123, 'proteinas_magras', 'Salchichas light', '1 unidad', 30, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (124, 'proteinas_magras', 'Sardinas', '2 unidades', 30, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (125, 'proteinas_magras', 'Scoop de proteína (GNC, ISO 100, etc)', '1/3 de scoop', 10, 'g', 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (126, 'proteinas_magras', 'Yogurt Griego (pricemart o similar)', '1/3 taza', 75, 'g', 75, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (127, 'proteinas_medias', 'Pollo con Piel', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (128, 'proteinas_medias', 'Carne de Res con Grasa Visible', '1 cajita de fósforos', 40, 'g', 35, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (129, 'proteinas_medias', 'Chuleta de Cerdo', '1 cajita de fósforos', 40, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (130, 'proteinas_medias', 'Huevo Entero', '1 unidad grande', 55, 'g', 55, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (131, 'proteinas_medias', 'Queso Semiduro', '1 cajita de fósforos', 30, 'g', 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (132, 'proteinas_medias', 'Queso Ricotta, Feta', '¼ de taza', NULL, NULL, 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (133, 'proteinas_medias', 'Queso Maduro tipo Mozzarella, Gouda, Edam', '1 cajita de fósforos', 25, 'g', 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (134, 'proteinas_medias', 'Queso Blanco o Fresco tipo turrialba', '1 cajita de fósforos', 25, 'g', 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (135, 'lacteos', 'Leche Descremada', '1 taza', NULL, NULL, 250, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (136, 'lacteos', 'Leche Descremada en Polvo', '3 cucharadas', NULL, NULL, 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (137, 'lacteos', 'Leche de soya', '1 taza', NULL, NULL, 250, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (138, 'lacteos', 'Yogurt Natural bajo en Grasa (Revisar Etiqueta)', '½ taza', NULL, NULL, 150, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (139, 'lacteos', 'Helado Light bajo en Grasa', '½ taza', NULL, NULL, 125, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (140, 'lacteos', 'Yogurt Griego', '½ taza', NULL, NULL, 150, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (141, 'frutos_secos', 'Almendras', '¼ de taza', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (142, 'frutos_secos', 'Nueces Mixtas', '¼ de taza', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (143, 'frutos_secos', 'Maní', '¼ de taza', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (144, 'frutos_secos', 'Mantequilla de Maní, Almendras, etc', '2 cucharadas', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (145, 'frutos_secos', 'Marañón', '¼ de taza', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (146, 'frutos_secos', 'Pistachos', '¼ de taza', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (147, 'grasas_saturadas', 'Aceite de Coco', '1 cucharadita', NULL, NULL, 5, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (148, 'grasas_saturadas', 'Crema Dulce', '1 cucharada', NULL, NULL, 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (149, 'grasas_saturadas', 'Coco Rayado', '2 cucharadas', NULL, NULL, 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (150, 'grasas_saturadas', 'Chocolate 80%', '1 cuadrito', NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (151, 'grasas_saturadas', 'Leche de Coco', '2 cucharadas', NULL, NULL, 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (152, 'grasas_saturadas', 'Mantequilla', '1 cucharadita', NULL, NULL, 5, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (153, 'grasas_saturadas', 'Natilla', '2 cucharadas', NULL, NULL, 25, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (154, 'grasas_saturadas', 'Natilla Light', '3 cucharadas', NULL, NULL, 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (155, 'grasas_saturadas', 'Queso Crema', '1 cucharada', NULL, NULL, 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (156, 'grasas_saturadas', 'Queso Crema Light', '2 cucharadas', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (157, 'grasas_saturadas', 'Paté', '1 cucharada', NULL, NULL, 40, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (158, 'grasas_saturadas', 'Tocineta', '1 tirita', NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (159, 'grasas_saturadas', 'Pepperoni, Salami', '5 unidades', NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (160, 'grasas_saturadas', 'Queso Azul, Americano, Cheddar, Parmesano', '1 slice o 1 cda', NULL, NULL, 15, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (161, 'grasas_monoinsaturadas', 'Aceite Oliva, Canola, Ajonjolí', '1 cucharadita', NULL, NULL, 5, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (162, 'grasas_monoinsaturadas', 'Aceitunas Negras', '15 unidades peq.', NULL, NULL, 50, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (163, 'grasas_monoinsaturadas', 'Aceitunas Verdes', '12 unidades', NULL, NULL, 30, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (164, 'grasas_monoinsaturadas', 'Aguacate', '¼ unidad', NULL, NULL, 35, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (165, 'grasas_monoinsaturadas', 'Ajonjolí', '1 cucharada', NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (166, 'grasas_monoinsaturadas', 'Almendras', '9 unidades', NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (167, 'grasas_monoinsaturadas', 'Maní', NULL, NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (168, 'grasas_monoinsaturadas', 'Cualquier tipo de semilla y en forma de mantequilla', NULL, NULL, NULL, 10, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (169, 'grasas_poliinsaturadas', 'Aceite Maíz, Girasol, Soya', '1 cucharadita', NULL, NULL, 5, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (170, 'grasas_poliinsaturadas', 'Chía', '1 cucharada', NULL, NULL, 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (171, 'grasas_poliinsaturadas', 'Linaza', '1 cucharada', NULL, NULL, 12, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (172, 'grasas_poliinsaturadas', 'Margarina', '1 cucharadita', NULL, NULL, 5, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (173, 'grasas_poliinsaturadas', 'Mayonesa', '1 cucharadita', NULL, NULL, 7, 'g', NULL, NULL, NULL, NULL, NULL, NULL),
    (174, 'grasas_poliinsaturadas', 'Mayonesa Light', '1 cucharada', NULL, NULL, 20, 'g', NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (175, 'alimentos_fiesteros', 'Whisky, ron, vodka, licores, etc', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 1, 80, 0, 45, 1.5),
    (176, 'alimentos_fiesteros', 'Vino blanco o tinto', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 2, 160, 1, 145, 1.5),
    (177, 'alimentos_fiesteros', 'Sangría', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 3, 250, 0, 145, 1.5),
    (178, 'alimentos_fiesteros', 'Cerveza light (ultra, coors, imperial light, adán eva)', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 1, NULL, NULL, 350, NULL),
    (179, 'alimentos_fiesteros', 'Cerveza regular', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 2, NULL, NULL, 350, NULL),
    (180, 'alimentos_fiesteros', 'Pizza pasta delgada 1 slice', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 3, 240, 0, NULL, NULL),
    (181, 'alimentos_fiesteros', 'Papas fritas pequeñas', NULL, NULL, NULL, NULL, NULL, 'carbohidrato', 3, 240, 0, NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO portion (id, section_id, name, measurement, raw_quantity, raw_unit, cooked_quantity, cooked_unit, equivalent_group_id, equivalent_portions, stated_kcal, kcal_approximate, volume_ml, volume_oz) VALUES
    (182, 'alimentos_libres', 'Vinagre balsámico en spray', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (183, 'alimentos_libres', 'Chile picante a base de vegetales', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (184, 'alimentos_libres', 'Mostaza amarilla', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (185, 'alimentos_libres', 'Salsa de tomate Delga-C (hasta 4 cdas)', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (186, 'alimentos_libres', 'Condimentos', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (187, 'alimentos_libres', 'Jugo de Limón', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (188, 'alimentos_libres', 'Especias', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (189, 'alimentos_libres', 'Leche de almendras sin azúcar (hasta 200ml)', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (190, 'alimentos_libres', 'Clight de cualquier sabor', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (191, 'alimentos_libres', 'Gelatina Light', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (192, 'alimentos_libres', 'Suspiros sweetwell', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (193, 'alimentos_libres', 'Gaseosas light o zero', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (194, 'alimentos_libres', 'Té frío zero', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),
    (195, 'alimentos_libres', 'Cualquier bebida sin calorías', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

-- Las flechas son dirigidas y las equivalencias energéticas son aproximadas.

INSERT INTO exchange_node (id, cycle, label, source_page) VALUES
    ('3_proteinas_magras', 1, '3 proteínas magras', 8),
    ('2_carbohidratos', 1, '2 carbohidratos', 8),
    ('1_lacteo_1_fruta', 1, '1 lácteo + 1 fruta', 8),
    ('2_proteinas_medias', 1, '2 proteínas medias', 8),
    ('1_frutos_secos', 1, '1 porción de frutos secos', 8),
    ('2_grasas', 2, '2 grasas', 8),
    ('1_carbohidrato', 2, '1 carbohidrato', 8),
    ('2_proteinas_magras', 2, '2 proteínas magras', 8),
    ('media_frutos_secos', 2, '0,5 porciones de frutos secos', 8),
    ('1_lacteo', 2, '1 lácteo', 8)
ON CONFLICT DO NOTHING;

INSERT INTO exchange_part (node_id, group_id, portions) VALUES
    ('3_proteinas_magras', 'proteina_magra', 3),
    ('2_carbohidratos', 'carbohidrato', 2),
    ('1_lacteo_1_fruta', 'lacteo', 1),
    ('1_lacteo_1_fruta', 'fruta', 1),
    ('2_proteinas_medias', 'proteina_media', 2),
    ('1_frutos_secos', 'frutos_secos', 1),
    ('2_grasas', 'grasa', 2),
    ('1_carbohidrato', 'carbohidrato', 1),
    ('2_proteinas_magras', 'proteina_magra', 2),
    ('media_frutos_secos', 'frutos_secos', 0.5),
    ('1_lacteo', 'lacteo', 1)
ON CONFLICT DO NOTHING;

INSERT INTO exchange_edge (from_id, to_id) VALUES
    ('3_proteinas_magras', '2_carbohidratos'),
    ('2_carbohidratos', '1_lacteo_1_fruta'),
    ('1_lacteo_1_fruta', '2_proteinas_medias'),
    ('2_proteinas_medias', '1_frutos_secos'),
    ('1_frutos_secos', '3_proteinas_magras'),
    ('2_grasas', '1_carbohidrato'),
    ('1_carbohidrato', '2_proteinas_magras'),
    ('2_proteinas_magras', 'media_frutos_secos'),
    ('media_frutos_secos', '1_lacteo'),
    ('1_lacteo', '2_grasas')
ON CONFLICT DO NOTHING;
