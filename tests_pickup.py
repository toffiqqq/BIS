"""Тесты пунктов выдачи и новой шапки (меню пользователя, язык, тема)."""
from django.test import TestCase
from django.urls import reverse

from . import phone_auth
from .context_processors import SESSION_KEY
from .models import Category, ItemListing, PickupPoint, User

PASSWORD = 'StrongPassword123!'


class PickupPointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer', password=PASSWORD,
                                             phone='+77010000011', first_name='Dana')
        self.point = PickupPoint.objects.get(address='ул. Толе би, 59')

    def test_migration_creates_ten_points(self):
        self.assertEqual(PickupPoint.objects.count(), 10)

    def test_page_lists_all_points(self):
        response = self.client.get(reverse('pickup_points'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['points']), 10)
        self.assertContains(response, 'пр. Абая, 44')

    def test_user_choice_is_saved_and_shown_in_header(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('pickup_points'), {'point': self.point.pk}, follow=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.pickup_point, self.point)
        self.assertContains(response, 'class="pickup-text">ул. Толе би, 59<')

    def test_guest_choice_is_kept_in_session(self):
        response = self.client.post(reverse('pickup_points'), {'point': self.point.pk}, follow=True)
        self.assertEqual(self.client.session[SESSION_KEY], self.point.pk)
        self.assertContains(response, 'ул. Толе би, 59')

    def test_guest_choice_moves_to_profile_after_login(self):
        self.client.post(reverse('pickup_points'), {'point': self.point.pk})
        self.client.post(reverse('login'), {'phone': self.user.phone})
        code = self.client.session[phone_auth.SESSION_KEY]['demo_code']
        self.client.post(reverse('verify_phone'), {'code': code})
        self.user.refresh_from_db()
        self.assertEqual(self.user.pickup_point, self.point)

    def test_unknown_point_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('pickup_points'), {'point': 999999}, follow=True)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.pickup_point)
        self.assertContains(response, 'Choose a pickup point from the list.')

    def test_next_redirect_stays_on_site(self):
        self.client.force_login(self.user)
        ok = self.client.post(reverse('pickup_points'), {'point': self.point.pk, 'next': '/profile/'})
        self.assertRedirects(ok, '/profile/', fetch_redirect_response=False)
        evil = self.client.post(reverse('pickup_points'), {'point': self.point.pk, 'next': 'https://evil.example/'})
        self.assertRedirects(evil, reverse('item_list'), fetch_redirect_response=False)

    def test_deleting_point_resets_choice(self):
        self.user.pickup_point = self.point
        self.user.save()
        self.point.delete()
        self.user.refresh_from_db()
        self.assertIsNone(self.user.pickup_point)

    def test_item_page_shows_pickup_line(self):
        seller = User.objects.create_user(username='seller', password=PASSWORD, phone='+77010000012')
        item = ItemListing.objects.create(title='Lamp', price=3000, seller=seller,
                                          category=Category.objects.create(name='Household'),
                                          description='Desk lamp, works fine.')
        self.user.pickup_point = self.point
        self.user.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse('item_detail', args=[item.pk]))
        self.assertContains(response, 'class="delivery-line"')
        self.assertContains(response, 'ул. Толе би, 59')


class HeaderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='u_head', password=PASSWORD,
                                             phone='+77010000013', first_name='Aruzhan Sapar')

    def test_user_menu_has_all_links(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('item_list'))
        self.assertContains(response, 'class="user-menu"')
        self.assertContains(response, '>AS<')  # инициалы в аватаре
        for url in (reverse('profile'), reverse('pickup_points'), reverse('logout')):
            self.assertContains(response, f'href="{url}"')
        self.assertContains(response, '10,000 ₸')

    def test_guest_sees_login_and_pickup_chip(self):
        response = self.client.get(reverse('item_list'))
        self.assertNotContains(response, 'class="user-menu"')
        self.assertContains(response, 'Choose a pickup point')
        self.assertContains(response, 'class="theme-toggle"')

    def test_language_buttons_switch_language(self):
        response = self.client.post(reverse('set_language'), {'language': 'ru', 'next': '/'}, follow=True)
        self.assertContains(response, 'class="lang-option is-active" title="Русский"')
        self.assertContains(response, 'Выберите пункт выдачи')


class ProfilePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='u_prof', password=PASSWORD, phone='+77010000014',
                                             first_name='Dias', student_id='24B000001')
        self.client.force_login(self.user)

    def test_profile_hides_student_id_and_prototype_note(self):
        response = self.client.get(reverse('profile'))
        self.assertNotContains(response, '24B000001')
        self.assertNotContains(response, 'prototype')
        self.assertContains(response, 'class="profile-facts"')

    def test_withdraw_just_lowers_balance_and_says_sent(self):
        response = self.client.post(reverse('wallet', args=['withdraw']), {'withdraw-amount': '2500'}, follow=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.balance, 7500)
        self.assertContains(response, 'alert-success')
        self.assertContains(response, '>Sent<')

    def test_points_are_in_almaty(self):
        addresses = list(PickupPoint.objects.values_list('address', flat=True))
        self.assertEqual(len(addresses), 10)
        self.assertIn('пр. Абая, 44', addresses)
        self.assertNotIn('ул. Ясеневая, 14', addresses)
