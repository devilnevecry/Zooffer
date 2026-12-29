-- Geographic and breed vocabulary only. An operator must activate an area.
INSERT INTO city(id,ru,en,lat,lon,zone) VALUES
('saratov','Саратов','Saratov',51.533,46.034,'Europe/Saratov');
INSERT INTO district(id,city,ru,en,lat,lon) VALUES
('volzhskiy','saratov','Волжский','Volzhsky',51.545,46.065),
('kirovskiy','saratov','Кировский','Kirovsky',51.56,46.01),
('leninskiy','saratov','Ленинский','Leninsky',51.59,45.96),
('oktyabrskiy','saratov','Октябрьский','Oktyabrsky',51.52,46.00),
('frunzenskiy','saratov','Фрунзенский','Frunzensky',51.532,46.005),
('zavodskoy','saratov','Заводской','Zavodskoy',51.48,45.96),
('gagarinskiy','saratov','Гагаринский','Gagarinsky',51.64,46.07);
INSERT INTO breed VALUES
('mixed-dog','dog','Метис или неизвестно','Mixed or unknown'),
('border-collie','dog','Бордер-колли','Border Collie'),
('welsh-corgi','dog','Вельш-корги пемброк','Pembroke Welsh Corgi'),
('golden','dog','Золотистый ретривер','Golden Retriever'),
('lab','dog','Лабрадор-ретривер','Labrador Retriever'),
('beagle','dog','Бигль','Beagle'),
('german-shepherd','dog','Немецкая овчарка','German Shepherd Dog'),
('husky','dog','Сибирский хаски','Siberian Husky'),
('poodle','dog','Пудель','Poodle'),
('spitz','dog','Немецкий шпиц','German Spitz'),
('yorkie','dog','Йоркширский терьер','Yorkshire Terrier'),
('dachshund','dog','Такса','Dachshund'),
('samoyed','dog','Самоед','Samoyed'),
('jack-russell','dog','Джек-рассел-терьер','Jack Russell Terrier'),
('chihuahua','dog','Чихуахуа','Chihuahua'),
('mixed-cat','cat','Домашняя или неизвестно','Domestic or unknown'),
('maine-coon','cat','Мейн-кун','Maine Coon'),
('siberian','cat','Сибирская','Siberian'),
('british','cat','Британская короткошёрстная','British Shorthair'),
('russian-blue','cat','Русская голубая','Russian Blue'),
('bengal','cat','Бенгальская','Bengal'),
('abyssinian','cat','Абиссинская','Abyssinian'),
('siamese','cat','Сиамская','Siamese'),
('ragdoll','cat','Рэгдолл','Ragdoll'),
('sphynx','cat','Канадский сфинкс','Sphynx'),
('persian','cat','Персидская','Persian');
