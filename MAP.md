# MAP v3 | project=Chevron-Stitch-Renderer | entry=chevron_cli | loc=77/80
# legend: U=node E=edge A=asset | col2: *=под пломбой -=живой | col5: -> = без договорных стыков
# (техзона) | bud:- = бюджета нет
U config detprof/config.py - 94 -> raid:off bud:- entry:no nb:seals,cli
U seals detprof/seals.py - 217 -> raid:off bud:- entry:no nb:config,cli
U cli detprof/cli.py - 249 -> raid:off bud:- entry:no nb:main,config,seals,fixtures
U main detprof/__main__.py - 10 -> raid:off bud:- entry:no nb:cli
U schema detprof/schema.py - 201 -> raid:off bud:- entry:no nb:rules
U rules detprof/rules.py - 143 -> raid:off bud:- entry:no nb:schema
U g1 detprof/g1_integrity.py - 220 -> raid:off bud:- entry:no nb:config,seals,maplib,wavelock
U maplib detprof/maplib.py - 206 -> raid:off bud:- entry:no nb:-
U fixtures detprof/fixtures.py - 249 -> raid:off bud:- entry:no nb:schema,rules
U g2 detprof/g2_contracts.py - 250 -> raid:off bud:- entry:no nb:fixtures,schema,rules,config
U probe detprof/probe.py - 242 -> raid:off bud:- entry:no nb:config,fixtures
U bench detprof/bench.py - 242 -> raid:off bud:- entry:no nb:config,heatmap
U heatmap detprof/heatmap.py - 137 -> raid:off bud:- entry:no nb:bench,config
U g5 detprof/g5_seams.py - 199 -> raid:off bud:- entry:no nb:g2,rules,schema
U build detprof/build.py - 244 -> bud:- nb:bench,config,fixtures,heatmap,probe,seals,wavelock
U brief detprof/brief.py - 99 -> raid:off bud:- entry:no nb:config,seals,wavelock
U wavelock detprof/wavelock.py - 220 -> raid:off bud:- entry:no nb:config,seals
# W0: 23 рабочих узла, 2 пакета и точка входа; loc=0 до создания файла.
# E skip: планируемая связь, не подтверждённый импорт; W1 делится на W1.1 и W1.2.
# Реестр и план отслеживаются как U, чтобы проверять точное число строк.
U errors src/errors.py - 114 -> raid:off bud:- entry:no nb:textio,raster
U textio src/textio.py - 118 -> raid:off bud:- entry:no nb:errors
U raster src/raster.py - 229 -> raid:off bud:- entry:no nb:errors
U resample src/resample.py - 145 -> raid:off bud:- entry:no nb:raster,errors
U decode_png src/nodes/decode_png.py - 225 -> raid:off bud:- entry:no nb:raster,errors
U decode_bmp src/nodes/decode_bmp.py - 106 -> raid:off bud:- entry:no nb:raster,errors
U decode_ppm src/nodes/decode_ppm.py - 122 -> raid:off bud:- entry:no nb:raster,errors
U encode_png src/nodes/encode_png.py - 66 -> raid:off bud:- entry:no nb:raster,errors
U load_image src/nodes/load_image.py - 83 -> bud:- nb:decode_png,decode_bmp,decode_ppm,errors
U svg_path src/nodes/svg_path.py - 140 -> raid:off bud:- entry:no nb:svg_arc,errors
U svg_arc src/nodes/svg_arc.py - 125 -> raid:off bud:- entry:no nb:errors
U svg_scene src/nodes/svg_scene.py - 218 -> raid:off bud:- entry:no nb:svg_path,svg_xform,errors
U svg_xform src/nodes/svg_xform.py - 81 -> raid:off bud:- entry:no nb:errors
U svg_raster src/nodes/svg_raster.py - 244 -> bud:- nb:svg_scene,svg_arc,svg_xform,raster,errors
U catalog src/nodes/catalog.py - 155 -> raid:off bud:- entry:no nb:errors
U color_metric src/nodes/color_metric.py - 110 -> raid:off bud:- entry:no nb:catalog,errors
U quantize src/nodes/quantize.py - 172 -> raid:off bud:- nb:median_cut,color_metric,raster,errors
U median_cut src/nodes/median_cut.py - 118 -> raid:off bud:- entry:no nb:errors
U params src/params.py - 185 -> raid:off bud:- entry:no nb:errors
U map_threads src/nodes/map_threads.py - 185 -> raid:off bud:- nb:catalog,color_metric,errors
U stitch src/nodes/stitch.py - 158 -> raid:off bud:- entry:no nb:fills,params,errors
U fills src/nodes/fills.py - 117 -> raid:off bud:- entry:no nb:errors
U fill_chevron src/nodes/fill_chevron.py - 135 -> raid:off bud:- entry:no nb:fills,errors
U render_fill src/nodes/render_fill.py - 179 -> bud:- nb:fills,stitch,map_threads,quantize,raster
U engine src/engine.py - 192 -> raid:off bud:- entry:no nb:errors,raster
U src_init src/__init__.py - 1 -> raid:off bud:- entry:no nb:-
U nodes_init src/nodes/__init__.py - 8 -> raid:off bud:- entry:no nb:-
U chevron_cli src/cli.py - 131 -> raid:off bud:- entry:yes nb:engine,errors
U registry contracts/REGISTRY.json - 172 -> raid:off bud:- entry:no nb:-
U plan fixtures/PLAN.md - 89 -> raid:off bud:- entry:no nb:-
E load_image decode_png skip # план W0
E load_image decode_bmp skip # план W0
E load_image decode_ppm skip # план W0
E load_image svg_raster skip # план W0
E svg_scene svg_path skip # план W0
E svg_scene svg_arc skip # план W0
E svg_raster svg_scene skip # план W0
E map_threads catalog skip # план W0
E map_threads color_metric skip # план W0
E fill_chevron fills skip # план W0
E render_fill stitch skip # план W0
E render_fill fills skip # план W0
E engine params 1 # W15: импорт подтверждён
E engine resample 1 # W15: импорт подтверждён
E engine load_image 1 # W15: импорт подтверждён
E engine quantize 1 # W15: импорт подтверждён
E engine map_threads 1 # W15: импорт подтверждён
E engine render_fill 1 # W15: импорт подтверждён
E engine encode_png 1 # W15: импорт подтверждён
E engine textio 1 # W15: импорт подтверждён
E chevron_cli engine 1 # W15: импорт подтверждён
E render_fill catalog 1 # W14: импорт подтверждён
E render_fill params 1 # W14: импорт подтверждён
E render_fill errors 1 # W14: импорт подтверждён
