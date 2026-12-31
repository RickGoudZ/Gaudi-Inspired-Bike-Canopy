import bpy,os
D=bpy.data
D.collections['01   |   168 single collars'].name='01   |   166 single collars'
D.collections['02   |   Six shared collars'].name='02   |   Six shared collars and two crown keepers'
D.collections['03   |   42 paired beam connections'].name='03   |   40 paired beam connections'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R06.blend'),compress=True)
