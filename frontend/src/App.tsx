import { Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { en } from "./i18n/en";
import { AdminPage } from "./pages/AdminPage";
import { BookingPage } from "./pages/BookingPage";
import { BookingStartPage } from "./pages/BookingStartPage";
import { HomePage } from "./pages/HomePage";
import { LandlordPage } from "./pages/LandlordPage";
import { ModerationPage } from "./pages/ModerationPage";
import { ModeratorPage } from "./pages/ModeratorPage";
import { MyBookingsPage } from "./pages/MyBookingsPage";
import { ChangePasswordPage, ForgotPasswordPage, ResetPasswordPage } from "./pages/PasswordPages";
import { PremisePage } from "./pages/PremisePage";
import { PremisePhotosPage } from "./pages/PremisePhotosPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SignInPage, SignUpPage } from "./pages/AuthPages";
import { TopUpPage } from "./pages/TopUpPage";

export function App() {
  const guard = (page: React.ReactNode) => <RequireAuth>{page}</RequireAuth>;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="premises/:id" element={<PremisePage />} />
        <Route path="sign-in" element={<SignInPage />} />
        <Route path="sign-up" element={<SignUpPage />} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="profile" element={guard(<ProfilePage />)} />
        <Route path="profile/password" element={guard(<ChangePasswordPage />)} />
        <Route path="book" element={guard(<BookingStartPage />)} />
        <Route path="bookings/:id" element={guard(<BookingPage />)} />
        <Route path="my/bookings" element={guard(<MyBookingsPage />)} />
        <Route path="landlord" element={guard(<LandlordPage />)} />
        <Route path="landlord/premises/:id/photos" element={guard(<PremisePhotosPage />)} />
        <Route path="moderation" element={guard(<ModerationPage />)} />
        <Route path="moderator" element={guard(<ModeratorPage />)} />
        <Route path="admin" element={guard(<AdminPage />)} />
        <Route path="top-up" element={guard(<TopUpPage />)} />
        <Route path="*" element={<p>{en.notFound}</p>} />
      </Route>
    </Routes>
  );
}
