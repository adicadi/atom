/** Locale-owned CadCraft tab copy. */

/** English dictionary; its keys are the dictionary key set. */
export const en = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'Draft 2D drawings with the agent',
  'frame.title': 'CadCraft drawing',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<string, string>

/** CadCraft dictionary key union. */
export type CadcraftKey = keyof typeof en

/** Chinese dictionary with the same keys. */
export const zh = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': '与智能体一起绘制二维图纸',
  'frame.title': 'CadCraft 图纸',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** Japanese dictionary with the same keys. */
export const ja = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'エージェントと 2D 図面を作成',
  'frame.title': 'CadCraft 図面',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** Spanish dictionary with the same keys. */
export const es = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'Dibuja planos 2D con el agente',
  'frame.title': 'Plano de CadCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** French dictionary with the same keys. */
export const fr = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'Dessiner des plans 2D avec l’agent',
  'frame.title': 'Plan CadCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** German dictionary with the same keys. */
export const de = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': '2D-Zeichnungen mit dem Agenten erstellen',
  'frame.title': 'CadCraft-Zeichnung',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** Russian dictionary with the same keys. */
export const ru = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'Создавайте 2D-чертежи вместе с агентом',
  'frame.title': 'Чертёж CadCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** Portuguese dictionary with the same keys. */
export const pt = {
  'type.label': 'CadCraft',
  'guide.title': 'CadCraft',
  'guide.description': 'Desenhe plantas 2D com o agente',
  'frame.title': 'Desenho do CadCraft',
  'factory.label': 'AtomLine 3D',
  'factory.title': 'AtomLine 3D factory',
} satisfies Record<CadcraftKey, string>

/** Locale namespace of this plugin. */
export const NS = 'cadcraft'

declare module '@deepseek-ai/dsh-client-ui-slots/client' {
  interface LocaleNamespaceMap {
    /** CadCraft tab labels. */
    cadcraft: CadcraftKey
  }
}
