// Every text the interface shows lives here, so the language can be changed in one place.
export const messages = {
  app: {
    title: 'Проекти',
  },
  common: {
    loading: 'Зареждане…',
    retry: 'Опитай отново',
    cancel: 'Отказ',
    save: 'Запази',
    add: 'Добави',
    networkError: 'Няма връзка със сървъра. Опитайте отново.',
    forbidden: 'Нямате право за това действие.',
    notFound: 'Търсеното не е намерено.',
    tooManyAttempts: 'Твърде много грешни опити. Изчакайте няколко минути и опитайте отново.',
    csrfFailed: 'Заявката не бе потвърдена. Презаредете страницата и опитайте отново.',
    unknownError: 'Възникна грешка. Опитайте отново.',
  },
  auth: {
    login: 'Вход',
    register: 'Регистрация',
    logout: 'Изход',
    accountMenu: 'Меню на акаунта',
    username: 'Потребителско име',
    email: 'Имейл (по избор)',
    password: 'Парола',
    noAccount: 'Нямаш акаунт?',
    haveAccount: 'Вече имаш акаунт?',
    invalidCredentials: 'Грешно потребителско име или парола.',
    usernameTaken: 'Това потребителско име е заето.',
  },
  projects: {
    title: 'Проекти',
    create: 'Нов проект',
    leadsOnly: 'Проекти създават само ръководители.',
    name: 'Име',
    description: 'Описание',
    dueDate: 'Краен срок',
    greeting: 'Здравей, {name}! Ето твоите проекти.',
    empty: 'Все още нямаш проекти. Създай първия.',
    noneYet: 'Все още не си добавен в проект. Ръководителят на проекта те добавя.',
    createdOn: 'Създаден на {date}',
    dueOn: 'Краен срок: {date}',
    lead: 'Ръководител: {name}',
    noLead: 'Без ръководител',
  },
  members: {
    title: 'Членове',
    add: 'Добави член',
    user: 'Потребител',
    role: 'Роля',
    you: '(ти)',
    empty: 'Все още няма членове.',
    noCandidates: 'Няма други потребители за добавяне.',
    alreadyMember: 'Този потребител вече е член на проекта.',
  },
  tasks: {
    title: 'Задачи',
    create: 'Нова задача',
    titleLabel: 'Заглавие',
    description: 'Описание',
    assignee: 'Изпълнител',
    noAssignee: 'Без изпълнител',
    status: 'Статус',
    dueDate: 'Краен срок',
    empty: 'Все още няма задачи.',
  },
  roles: {
    owner: 'Собственик',
    admin: 'Администратор',
    member: 'Член',
    viewer: 'Наблюдател',
  },
  statuses: {
    todo: 'Да се направи',
    in_progress: 'В процес',
    done: 'Готово',
  },
  notFound: {
    title: 'Страницата не е намерена',
    home: 'Към проектите',
  },
} as const

// Replaces "{name}"-style placeholders in a message.
export function fill(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (placeholder, key: string) => values[key] ?? placeholder)
}
