// Función Power Query (M) usada en el tablero: lee una carpeta de gold/publicacion_powerbi_csv
// Uso: = fnLeer("q02_matriz_canal_hora")   Conjuntos: q01_evolucion_mensual, q02_matriz_canal_hora,
//      q03_eficiencia_aml, q06_redes_mulas, q07_geografia
(conjunto as text) =>
let
    Cuenta = "<storage_account>",   // reemplazar por el nombre del storage account desplegado
    Origen = AzureStorage.DataLake("https://" & Cuenta & ".dfs.core.windows.net/gold/publicacion_powerbi_csv/" & conjunto),
    Csv = Table.SelectRows(Origen, each [Extension] = ".csv"),
    Tabla = Table.PromoteHeaders(Csv.Document(Csv{0}[Content], [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]),
    Numericas = List.Select(Table.ColumnNames(Tabla), (c) => List.AllTrue(List.Transform(List.FirstN(Table.Column(Tabla, c), 50), each _ = null or _ = "" or (try Number.From(_, "en-US") otherwise null) <> null))),
    Tipada = Table.TransformColumnTypes(Tabla, List.Transform(Numericas, each {_, type number}), "en-US")
in Tipada
